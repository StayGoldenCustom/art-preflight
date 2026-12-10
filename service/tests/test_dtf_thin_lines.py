"""DTF thin lines: white holds at 1 pt; coloured lines under the colour limit may not stick."""
import io
import numpy as np
from PIL import Image
from preflight.engine import run_preflight

# 1200 px across 4" = 300 DPI, so 1 pt is about 4.2 px.


def _run(line_rgb, line_px):
    a = np.zeros((1200, 1200, 4))
    a[:, :400] = (20, 40, 120, 255)                                   # thick block, full height
    a[600:600 + line_px, 400:] = (*line_rgb, 255)                     # the line under test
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
