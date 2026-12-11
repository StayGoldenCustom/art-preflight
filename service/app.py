"""HTTP service for Lovable (web) and Slack to call.

POST /preflight   JSON {job_id, method, size_preset, file_url, file_name}
POST /preflight/upload   multipart (file, method, size_preset) for testing
POST /preflight/apply-review   JSON {result, review, reviewer} merges a visual review done by the caller
GET  /health

Auth: Authorization: Bearer <PREFLIGHT_SERVICE_KEY>
"""
from __future__ import annotations

import hmac
import logging
import os
import re
from pathlib import PurePosixPath
from urllib.parse import urlparse

import httpx
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

from preflight.engine import apply_review, load_rules, run_preflight

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("preflight.app")

SERVICE_KEY = os.environ.get("PREFLIGHT_SERVICE_KEY", "")
MAX_BYTES = int(os.environ.get("PREFLIGHT_MAX_MB", "100")) * 1024 * 1024
# comma, semicolon or space separated (the deploy script uses ";" because gcloud splits its flag on commas)
ALLOWED_HOST_SUFFIXES = tuple(h for h in re.split(r"[,;\s]+", os.environ.get("FILE_HOST_ALLOWLIST", ".supabase.co;.lovable.cloud")) if h)

app = FastAPI(title="Stay Golden Custom Artwork Preflight")
RULES = load_rules()


def require_key(authorization: str = Header(default="")):
    if not SERVICE_KEY:
        raise HTTPException(500, "PREFLIGHT_SERVICE_KEY is not set on the server.")
    token = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token, SERVICE_KEY):
        raise HTTPException(401, "Invalid key.")


class PreflightRequest(BaseModel):
    job_id: str
    method: str
    size_preset: str
    file_url: str
    file_name: str | None = None
    target_width_in: float | None = None   # optional final size entered by the Account Executive
    target_height_in: float | None = None


def _download(url: str) -> bytes:
    host = urlparse(url).hostname or ""
    if urlparse(url).scheme != "https" or not host.endswith(ALLOWED_HOST_SUFFIXES):
        raise HTTPException(400, "file_url must be an https link to the app's storage.")
    with httpx.stream("GET", url, timeout=60, follow_redirects=False) as r:
        if r.status_code != 200:
            raise HTTPException(400, f"Couldn't download the file (HTTP {r.status_code}).")
        chunks, total = [], 0
        for chunk in r.iter_bytes():
            total += len(chunk)
            if total > MAX_BYTES:
                raise HTTPException(413, "File is too large.")
            chunks.append(chunk)
    return b"".join(chunks)


@app.get("/health")
def health():
    return {"ok": True, "rules_version": RULES["version"]}


@app.post("/preflight", dependencies=[Depends(require_key)])
def preflight(req: PreflightRequest):
    data = _download(req.file_url)
    name = req.file_name or PurePosixPath(urlparse(req.file_url).path).name
    try:
        return run_preflight(data, name, req.method, req.size_preset, RULES, job_id=req.job_id,
                             target_width_in=req.target_width_in, target_height_in=req.target_height_in)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/preflight/upload", dependencies=[Depends(require_key)])
def preflight_upload(file: UploadFile = File(...), method: str = Form(...), size_preset: str = Form(...),
                     use_vision: bool = Form(True), target_width_in: float | None = Form(None),
                     target_height_in: float | None = Form(None)):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is too large.")
    try:
        return run_preflight(data, file.filename or "upload", method, size_preset, RULES, use_vision=use_vision,
                             target_width_in=target_width_in, target_height_in=target_height_in)
    except ValueError as e:
        raise HTTPException(400, str(e))


class ReviewRequest(BaseModel):
    result: dict                       # the /preflight result, as returned (images may be dropped)
    review: dict                       # JSON matching result.review.request.schema
    reviewer: str = Field(default="lovable-ai", max_length=40)


@app.post("/preflight/apply-review", dependencies=[Depends(require_key)])
def preflight_apply_review(req: ReviewRequest):
    try:
        return apply_review(req.result, req.review, RULES, reviewer=req.reviewer)
    except ValueError as e:
        raise HTTPException(400, str(e))
