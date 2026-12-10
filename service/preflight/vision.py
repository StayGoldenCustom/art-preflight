"""Claude vision review: judgement calls the pixel checks can't make, plus the summary.

Set ANTHROPIC_API_KEY (or sign in with `ant auth login` on a dev machine).
PREFLIGHT_MODEL / PREFLIGHT_EFFORT override the model and effort.
If the call fails, preflight still returns its measured checks.
"""
from __future__ import annotations

import base64
import json
import logging
import os

import anthropic

log = logging.getLogger("preflight.vision")

MODEL = os.environ.get("PREFLIGHT_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("PREFLIGHT_EFFORT", "medium")

SCHEMA = {
    "type": "object",
    "properties": {
        "photo_realistic": {"type": "boolean"},
        "has_gradients": {"type": "boolean"},
        "has_hatching": {"type": "boolean"},
        "photo_of_object": {"type": "boolean"},
        "has_contact_details": {"type": "boolean"},
        "photo_of_people": {"type": "boolean"},
        "has_distressed_texture": {"type": "boolean"},
        "smallest_text_height_fraction": {
            "type": ["number", "null"],
            "description": "Height of the smallest text's capital letters as a fraction of the whole artwork's height, or null if there is no text.",
        },
        "fine_detail_concerns": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["photo_realistic", "has_gradients", "has_hatching", "photo_of_object", "has_contact_details", "photo_of_people", "has_distressed_texture", "smallest_text_height_fraction",
                 "fine_detail_concerns", "summary"],
    "additionalProperties": False,
}

OPTIONAL = ("has_hatching", "photo_of_object", "has_contact_details", "photo_of_people", "has_distressed_texture")

SYSTEM = """You review customer artwork for Stay Golden Custom, a custom apparel decorator (screen print, DTF transfers, embroidery). \
An automated preflight has already measured the file. You add the judgement calls a measurement can't make, and write a short summary for the Account Executive who submitted it.

The artwork is shown on a mid-grey background so white areas are visible. The grey is not part of the art.

Answer:
- photo_realistic: true if the art relies on photographic or painterly detail (continuous tone, realistic shading, textures) rather than flat shapes and text.
- has_gradients: true if any area blends smoothly from one colour to another.
- has_hatching: true if shading or texture is drawn with many fine parallel or cross-hatched lines, stippling or engraving-style linework (like a woodcut or vintage illustration), rather than solid areas.
- photo_of_object: true if the image is a photograph or scan of a physical item (a sign, shirt, embroidered patch, sticker, vehicle or storefront: look for glare, lighting, perspective, fabric or surface texture) rather than the digital artwork file itself.
- has_contact_details: true if the art includes a street address, phone number, website, email or social media handle.
- photo_of_people: true if the art includes a photograph of a real person's face or body (a headshot, portrait or group photo). Drawn or cartoon people are false.
- has_distressed_texture: true if lettering or shapes have a deliberately worn, grunge, speckled, cracked or vintage-print texture (gaps and specks inside otherwise solid areas).
- smallest_text_height_fraction: estimate the cap height of the smallest text as a fraction of the artwork's total height. null if no text.
- fine_detail_concerns: for embroidery only, short phrases naming specific details likely to fill in, break up or merge when stitched (small text, thin outlines, tight gaps, textures, patterns). Don't list dashed or stitched-look borders: they're done as a running or bean stitch. Empty list for other methods or if none.
- summary: 1 to 3 plain sentences. Lead with whether it's ready to go. Name the most important problem and what to do about it. Use the measured results; don't contradict them. No jargon beyond what a salesperson knows, no em dashes, don't say "rep"."""


def enabled() -> bool:
    """Whether this service runs the review itself with Claude.
    PREFLIGHT_REVIEWER: claude | external | auto (default: Claude only if ANTHROPIC_API_KEY is set).
    With external, the caller runs the review (Lovable AI) and posts it to /preflight/apply-review."""
    mode = os.environ.get("PREFLIGHT_REVIEWER", "auto").lower()
    if mode == "claude":
        return True
    if mode in ("external", "off"):
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _client():
    return anthropic.Anthropic()


def _prompt(method_label: str, final_size_in, checks: list[dict]) -> str:
    measured = [{"check": c["label"], "status": c["status"], "detail": c.get("detail", "")}
                for c in checks if not c.get("from_review")]
    return (
        f"Decoration method: {method_label}\n"
        f"Size checked at: {final_size_in[0]:.2f} in wide x {final_size_in[1]:.2f} in high\n"
        f"Measured results:\n{json.dumps(measured, indent=1)}"
    )


def request(method_label: str, final_size_in, checks: list[dict]) -> dict:
    """Everything another model needs to run the same review: send `system`, then the review
    image (images.review) and `prompt` as the user message, and ask for JSON matching `schema`."""
    return {"system": SYSTEM, "prompt": _prompt(method_label, final_size_in, checks), "schema": SCHEMA}


def validate(review: dict) -> dict:
    """Check a review from another model against SCHEMA. Raises ValueError with a plain message."""
    if not isinstance(review, dict):
        raise ValueError("review must be a JSON object.")
    missing = [k for k in SCHEMA["required"] if k not in review and k not in OPTIONAL]  # older callers may omit these
    if missing:
        raise ValueError(f"review is missing: {', '.join(missing)}.")
    out = {}
    for k in ("photo_realistic", "has_gradients"):
        if not isinstance(review[k], bool):
            raise ValueError(f"review.{k} must be true or false.")
        out[k] = review[k]
    for k in OPTIONAL:
        v = review.get(k)
        if v is not None and not isinstance(v, bool):
            raise ValueError(f"review.{k} must be true or false.")
        out[k] = v
    f = review["smallest_text_height_fraction"]
    if f is not None and (isinstance(f, bool) or not isinstance(f, (int, float)) or not 0 <= f <= 1):
        raise ValueError("review.smallest_text_height_fraction must be a number from 0 to 1, or null.")
    out["smallest_text_height_fraction"] = f
    c = review["fine_detail_concerns"]
    if not isinstance(c, list) or not all(isinstance(x, str) for x in c):
        raise ValueError("review.fine_detail_concerns must be a list of short phrases.")
    out["fine_detail_concerns"] = [x.strip()[:200] for x in c if x.strip()][:10]
    if not isinstance(review["summary"], str):
        raise ValueError("review.summary must be text.")
    out["summary"] = review["summary"].strip()[:1000]
    return out


def review(png_bytes: bytes, method_label: str, final_size_in: tuple[float, float], checks: list[dict]) -> dict | None:
    prompt = _prompt(method_label, final_size_in, checks)
    try:
        resp = _client().beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
            system=SYSTEM,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                 "data": base64.standard_b64encode(png_bytes).decode()}},
                    {"type": "text", "text": prompt},
                ],
            }],
        )
    except anthropic.AuthenticationError:
        log.warning("Vision review skipped: no valid Anthropic credentials.")
        return None
    except anthropic.RateLimitError:
        log.warning("Vision review skipped: rate limited.")
        return None
    except anthropic.APIStatusError as e:
        log.warning("Vision review failed: %s %s", e.status_code, e.message)
        return None
    except anthropic.APIConnectionError:
        log.warning("Vision review failed: could not reach the API.")
        return None
    except anthropic.AnthropicError as e:
        log.warning("Vision review skipped: %s", e.__class__.__name__)
        return None

    if resp.stop_reason == "refusal":
        log.warning("Vision review declined.")
        return None
    text = next((b.text for b in resp.content if b.type == "text"), None)
    if not text:
        return None
    try:
        return validate(json.loads(text))
    except (json.JSONDecodeError, ValueError):
        log.warning("Vision review returned unreadable JSON.")
        return None
