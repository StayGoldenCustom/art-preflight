"""Texture check: stitched-look or photo art fails embroidery; flat raster art passes."""
import io
import numpy as np
from PIL import Image
from preflight.engine import run_preflight


def _png(arr):
    b = io.BytesIO(); Image.fromarray(arr.astype(np.uint8), "RGBA").save(b, "PNG"); return b.getvalue()


def _check(r, cid):
    return next(c for c in r["checks"] if c["id"] == cid)


def test_textured_art_needs_attention():
    rng = np.random.default_rng(1)
    a = np.zeros((800, 800, 4)); a[..., 3] = 0
    a[100:700, 100:700, :3] = np.array([200, 160, 60]) + rng.normal(0, 45, (600, 600, 3))
    a[100:700, 100:700, 3] = 255
    r = run_preflight(_png(np.clip(a, 0, 255)), "tex.png", "embroidery", "box_4x4", use_vision=False)
    c = _check(r, "texture")
    assert c["status"] == "attention" and "highlight" not in c


def test_flat_art_passes():
    a = np.zeros((800, 800, 4)); a[100:700, 100:400] = (20, 40, 120, 255); a[100:700, 400:700] = (230, 30, 40, 255)
    r = run_preflight(_png(a), "flat.png", "embroidery", "box_4x4", use_vision=False)
    assert _check(r, "texture")["status"] == "pass"


def test_low_resolution_and_mixed_background():
    rng = np.random.default_rng(2)
    a = np.zeros((120, 120, 4)); a[..., 3] = 255
    a[..., :3] = rng.integers(0, 255, (120, 120, 3))          # busy, non-solid edge
    a[30:90, 30:90, :3] = (20, 40, 120)
    r = run_preflight(_png(a), "low.png", "embroidery", "box_4x4", use_vision=False, target_width_in=3.5)
    assert _check(r, "min_resolution")["status"] == "fail"
    assert _check(r, "mixed_background")["status"] == "attention"


def test_flat_art_has_no_background_or_resolution_flags():
    a = np.zeros((1200, 1200, 4)); a[100:1100, 100:1100] = (20, 40, 120, 255)
    r = run_preflight(_png(a), "flat.png", "embroidery", "box_4x4", use_vision=False)
    assert _check(r, "min_resolution")["status"] == "pass"
    assert not any(c["id"] == "mixed_background" for c in r["checks"])


def test_wide_banner_note_only_with_small_detail():
    from preflight.engine import apply_review
    a = np.zeros((300, 1200, 4)); a[...] = (20, 40, 120, 255)
    clean = {"photo_realistic": False, "has_gradients": False, "smallest_text_height_fraction": None,
             "fine_detail_concerns": [], "summary": "ok"}
    r = run_preflight(_png(a), "banner.png", "embroidery", "box_4x4", use_vision=False, target_width_in=3.5)
    assert not any(c["id"] == "aspect_ratio" for c in apply_review(r, clean)["checks"])
    small = dict(clean, smallest_text_height_fraction=0.1)
    c = next(c for c in apply_review(r, small)["checks"] if c["id"] == "aspect_ratio")
    assert c["status"] == "attention" and "stacked" in c["detail"]
    r = run_preflight(_png(a), "banner.png", "embroidery", "hat", use_vision=False, target_width_in=3.5)
    assert not any(c["id"] == "aspect_ratio" for c in apply_review(r, small)["checks"])
