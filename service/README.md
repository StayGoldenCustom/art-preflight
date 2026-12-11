# Preflight service

Checks artwork for screen print, DTF and embroidery. Lovable and Slack call it; it returns the result JSON described in `../preflight-spec.md`.

Rules and thresholds come from `../preflight-rules.json`. Change them there.

## What each check uses

| Check | How |
|---|---|
| Line weight, transparency, clipping masks, pattern fills, gradients, placed images, live text, vector colour count | Reads the PDF drawing instructions (AI with PDF compatibility, PDF, EPS via Ghostscript). SVG clip/pattern/opacity/gradient come from the SVG source. |
| Thin shapes, soft edges, semi-transparent areas, background, raster colour count | Pixel analysis of the art rendered at final print size |
| Colours outside CMYK | Round trip through a CMYK profile (Ghostscript's default CMYK profile until we load the Falcon's own profile via `CMYK_PROFILE`) |
| Photo-realistic, gradients in raster art, text size, embroidery fine detail, summary | Claude (Opus 5.5) looking at the art plus the measured results |

If the Claude review is unavailable, the measured checks still return and the summary is written from them.

## Run locally

```powershell
cd "Art Preflight\service"
python -m pip install -r requirements.txt
python tests/make_samples.py
python -m pytest tests -q
python -m preflight.cli tests\samples\dtf_problems.png --method dtf --size wide_12 --out out --no-vision
```

Drop `--no-vision` to include the Claude review. That needs credentials: `ant auth login` (or set `ANTHROPIC_API_KEY`).

## API

All calls need `Authorization: Bearer <PREFLIGHT_SERVICE_KEY>`.

- `POST /preflight` with JSON `{job_id, method, size_preset, file_url, file_name}`. `file_url` must be an https signed URL on a host in `FILE_HOST_ALLOWLIST` (default `.supabase.co;.lovable.cloud`; comma, semicolon or space separated).
- `POST /preflight/upload` multipart `file, method, size_preset, use_vision` (for testing).
- `POST /preflight/apply-review` with JSON `{result, review, reviewer}`. When the service didn't run the visual review itself, the result has `review.done: false`, a `review.request` (system prompt, user prompt, JSON schema) and `images.review` (the art on grey). The caller (Lovable AI, prompt 10) runs the review and posts the answer here; the service applies the rules and returns the final result. Safe to call again with a newer review.
- `GET /health`

Images (`preview` and `overlay_*`) come back as PNG data URIs. Overlays are transparent PNGs the same size as the preview.

## Environment

| Variable | Purpose |
|---|---|
| `PREFLIGHT_SERVICE_KEY` | Shared secret Lovable sends. Required. |
| `ANTHROPIC_API_KEY` | For the Claude review |
| `FILE_HOST_ALLOWLIST` | Comma-separated host suffixes file URLs may come from |
| `PREFLIGHT_MAX_MB` | Upload limit, default 100 |
| `CMYK_PROFILE` | Path to the ICC profile for the gamut check |
| `PREFLIGHT_REVIEWER` | `auto` (default: Claude only if `ANTHROPIC_API_KEY` is set, otherwise the caller reviews), `claude`, or `external` |
| `PREFLIGHT_MODEL`, `PREFLIGHT_EFFORT` | Override model (default `claude-opus-5-5`) and effort (default `medium`) |

## Deploy (Google Cloud Run)

`../deploy-cloudrun.ps1` builds the container in Cloud Build (no Docker needed locally) and deploys to Cloud Run in Montreal with 2 GB memory, request-based billing and scale to zero. Steps you do first are listed at the top of the script. Re-run it to update.

Free allowances checked on Google's pricing pages (December 2026): Cloud Run request-based billing gets 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests per month per billing account, applied at Tier 1 prices (Montreal is Tier 2, so it stretches a bit less far). Cloud Build gets 2,500 build-minutes per month. Artifact Registry storage is free up to 0.5 GB; the script keeps only the two newest images to stay under it.

## Status

- Live at `https://sg-preflight-lebexpnwva-nn.a.run.app` (project `art-preflight`, Montreal). Claude review is off until the `anthropic-api-key` secret is added and the deploy script is rerun.
- If a first deploy fails with "default service account is missing required IAM permissions", wait a minute and rerun: the role grant is still propagating.

- 32 automated tests on synthetic samples pass (`tests/`), including the Lovable AI review merge.
- Not yet run against real customer artwork, and the live Claude review hasn't been called (wiring tested with a fake client).
- Thresholds marked `proposed` in the rules file need calibration against Matt's test set and the artwork + DST pairs.
