"""DTF thin lines: separate pieces only. White holds at 1 pt; coloured pieces under 2 pt may not stick.
A thin part touching a thicker shape is fine (width is measured across touching colours)."""
import io
import numpy as np
from PIL import Image
from preflight.engine import run_preflight

# 1200 px across 4" = 300 DPI, so 1 pt is about 4.2 px.


def _run(line_rgb, line_px):
    a = np.zeros((1200, 1200, 4))
    a[:, :400] = (20, 40, 120, 255)                                   # thick block, full height
    a[:, 1100:] = (20, 40, 120, 255)                                  # second block keeps the size at 4"
    a[600:600 + line_px, 440:540] = (*line_rgb, 255)                  # a 1/3" line on its own
    b = io.BytesIO(); Image.fromarray(a.astype(np.uint8), "RGBA").save(b, "PNG")
    r = run_preflight(b.getvalue(), "lines.png", "dtf", "box_4x4", use_vision=False, target_width_in=4)
    return next(c for c in r["checks"] if c["id"] == "fine_detail")


def test_white_line_at_1_5pt_passes():
    assert _run((255, 255, 255), 6)["status"] == "pass"


def test_coloured_line_at_1_5pt_needs_attention():
    c = _run((220, 30, 40), 6)
    assert c["status"] == "attention" and "may not stick" in c["detail"] and "choke" in c["detail"]


def test_white_line_under_1pt_needs_attention():
    c = _run((255, 255, 255), 3)
    assert c["status"] == "attention" and "White lines under 1 pt" in c["detail"]


def test_thick_coloured_line_passes():
    assert _run((220, 30, 40), 14)["status"] == "pass"


def test_thin_line_touching_a_thick_shape_is_fine():
    a = np.zeros((1200, 1200, 4))
    a[:, :400] = (20, 40, 120, 255)
    a[600:606, 400:] = (220, 30, 40, 255)          # 1.4 pt red, attached to the block
    b = io.BytesIO(); Image.fromarray(a.astype(np.uint8), "RGBA").save(b, "PNG")
    r = run_preflight(b.getvalue(), "t.png", "dtf", "box_4x4", use_vision=False, target_width_in=4)
    assert next(c for c in r["checks"] if c["id"] == "fine_detail")["status"] == "pass"


def test_black_outline_on_yellow_counts_as_one_width():
    a = np.zeros((1200, 1200, 4))
    a[:, :300] = (20, 40, 120, 255)
    a[600:606, 350:] = (230, 190, 30, 255)          # yellow 1.4 pt
    a[606:612, 350:] = (0, 0, 0, 255)               # black 1.4 pt right against it = 2.9 pt together
    b = io.BytesIO(); Image.fromarray(a.astype(np.uint8), "RGBA").save(b, "PNG")
    r = run_preflight(b.getvalue(), "t.png", "dtf", "box_4x4", use_vision=False, target_width_in=4)
    assert next(c for c in r["checks"] if c["id"] == "fine_detail")["status"] == "pass"


def test_light_colour_is_not_white():
    c = _run((250, 245, 225), 6)                    # cream, not #FFFFFF: choked like any colour
    assert c["status"] == "attention"


def test_long_thin_piece_holds():
    a = np.zeros((1200, 1200, 4))
    a[:, :400] = (20, 40, 120, 255)
    a[600:606, 440:] = (220, 30, 40, 255)           # 2.5" long on its own: enough to hold
    b = io.BytesIO(); Image.fromarray(a.astype(np.uint8), "RGBA").save(b, "PNG")
    r = run_preflight(b.getvalue(), "t.png", "dtf", "box_4x4", use_vision=False, target_width_in=4)
    assert next(c for c in r["checks"] if c["id"] == "fine_detail")["status"] == "pass"


def test_tiny_halftone_dots_flagged():
    a = np.zeros((1200, 1200, 4))
    a[:, :300] = (20, 40, 120, 255); a[:, 1100:] = (20, 40, 120, 255)
    for y in range(40, 1160, 12):
        for x in range(340, 1060, 12):
            a[y:y + 2, x:x + 2] = (200, 60, 40, 255)  # 2 px dots, about 0.5 pt
    b = io.BytesIO(); Image.fromarray(a.astype(np.uint8), "RGBA").save(b, "PNG")
    r = run_preflight(b.getvalue(), "t.png", "dtf", "box_4x4", use_vision=False, target_width_in=4)
    c = next(c for c in r["checks"] if c["id"] == "halftone_dots")
    assert c["status"] == "attention" and "Reduce the choke" in c["detail"]
