"""Screen print rules from the calibration with Matt (2026-12-11).

Art is 400 x 400 pt SVG. At 4" wide, 1 pt in the file prints at 0.72 pt; at 10" wide, 1.8 pt.
"""
import io

import numpy as np
from PIL import Image

from preflight import imaging
from preflight.engine import run_preflight

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" width="400pt" height="400pt" viewBox="0 0 400 400">'


def _run(body, width_in=4.0):
    svg = (HEAD + body + "</svg>").encode()
    r = run_preflight(svg, "t.svg", "screenprint", "box_4x4" if width_in <= 4 else "wide_12",
                      use_vision=False, target_width_in=width_in)
    return r, {c["id"]: c for c in r["checks"]}


FRAME = '<rect x="0" y="0" width="60" height="400" fill="#1b2a49"/><rect x="340" y="0" width="60" height="400" fill="#1b2a49"/>'


def test_same_colour_stroke_is_part_of_the_shape():
    # a navy shape with a thin navy stroke around it: just a bolder shape
    _, st = _run(FRAME + '<rect x="120" y="120" width="160" height="160" fill="#1b2a49" stroke="#1b2a49" stroke-width="0.5"/>')
    assert st["min_line_weight"]["status"] == "pass"


def test_thin_stroke_in_another_colour_fails():
    _, st = _run(FRAME + '<rect x="120" y="120" width="160" height="160" fill="#1b2a49" stroke="#f2b705" stroke-width="0.5"/>')
    assert st["min_line_weight"]["status"] == "fail"


def test_trace_outlines_flagged_not_counted_as_ink():
    # Image Trace leftover: every filled shape also drawn as a separate hairline grey outline
    shapes = "".join(f'<rect x="{x}" y="100" width="50" height="200" fill="#f0e6d2"/>'
                     f'<rect x="{x}" y="100" width="50" height="200" fill="none" stroke="#7c7879" stroke-width="0.1"/>'
                     for x in (20, 120, 220, 320))
    _, st = _run(shapes)
    assert st["trace_outlines"]["status"] == "attention"
    assert st["min_line_weight"]["status"] == "pass"
    assert st["max_colours"]["detail"].startswith("1 colour")


def _isolated_lines(n=12):
    # thin bars standing on their own, 0.8 pt in the file (0.58 pt at 4", 1.44 pt at 10")
    return "".join(f'<rect x="{80 + i * 20}" y="120" width="0.8" height="160" fill="#1b2a49"/>' for i in range(n))


def test_standalone_thin_detail_fails_small():
    _, st = _run(FRAME + _isolated_lines(), 4.0)
    assert st["min_line_weight"]["status"] == "fail"


def test_standalone_thin_detail_needs_attention_on_big_prints():
    # 0.3 pt in the file is 0.54 pt even at 10": still thin, but a big print only needs attention
    lines = "".join(f'<rect x="{80 + i * 20}" y="120" width="0.3" height="160" fill="#1b2a49"/>' for i in range(12))
    _, st = _run(FRAME + lines, 10.0)
    assert st["min_line_weight"]["status"] == "attention" and "unlikely to be noticed" in st["min_line_weight"]["detail"]


def test_thin_detail_attached_to_a_big_shape_needs_attention():
    # thin spikes growing out of a big block: less defined, but still prints
    spikes = "".join(f'<rect x="{70 + i * 20}" y="100" width="0.8" height="60" fill="#1b2a49"/>' for i in range(14))
    _, st = _run(FRAME + '<rect x="60" y="160" width="280" height="200" fill="#1b2a49"/>' + spikes, 4.0)
    assert st["min_line_weight"]["status"] == "attention" and "attached" in st["min_line_weight"]["detail"]


def test_white_lines_inside_a_dark_shape_are_measured():
    # per-ink: a thin white line inside a rounded navy badge has no outside edge
    lines = "".join(f'<rect x="60" y="{80 + i * 20}" width="280" height="0.6" fill="#ffffff"/>' for i in range(12))
    _, st = _run('<rect x="0" y="0" width="400" height="400" rx="40" fill="#1b2a49"/>' + lines, 4.0)
    assert st["min_line_weight"]["status"] == "fail"


def test_texture_of_tiny_dots_needs_attention():
    rng = np.random.default_rng(1)
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="0.5" fill="#5b2a86"/>' for x, y in rng.uniform(70, 330, (900, 2)))
    _, st = _run(FRAME + dots, 4.0)
    assert st["halftone_dots"]["status"] == "attention" and "mesh" in st["halftone_dots"]["detail"]
    assert st["halftone_dots"].get("highlight")   # the dots are highlighted on the preview


def test_plain_and_rich_black_are_one_ink():
    cols = {"k": (0.0, 0.0, 0.0), "rich": (0.065, 0.075, 0.082), "red": (0.9, 0.1, 0.1), "grey": (0.2, 0.2, 0.2)}
    assert imaging.merge_vector_colours(cols) == ["k", "red", "grey"]


def test_small_raster_flags_vectorize_source():
    a = np.zeros((300, 300, 4), np.uint8)
    a[50:250, 50:250] = (255, 255, 255, 255)
    b = io.BytesIO(); Image.fromarray(a, "RGBA").save(b, "PNG")
    r = run_preflight(b.getvalue(), "small.png", "screenprint", "box_4x4", use_vision=False, target_width_in=4)
    st = {c["id"]: c for c in r["checks"]}
    assert st["is_vector"]["status"] == "fail"
    assert st["vectorize_source"]["status"] == "attention" and "Clean & Redraw" in st["vectorize_source"]["detail"]


def test_flagged_checks_carry_customer_wording():
    """Every fail or attention result ends with a quote the Account Executive can pass on (Matt, 2026-12-11)."""
    import json, pathlib
    rules = json.loads((pathlib.Path(__file__).parents[2] / "preflight-rules.json").read_text(encoding="utf-8"))
    for m, mr in rules["methods"].items():
        for c in mr["checks"]:
            if c.get("on_fail") in ("fail", "attention") and c["id"] not in ("has_background",) or \
               (c["id"] == "has_background" and m != "embroidery"):
                keys = [k for k in c if k.startswith("customer")]
                assert keys, f"{m}/{c['id']} has no customer wording"
                for k in keys:
                    assert "—" not in c[k], f"{m}/{c['id']} {k} has an em dash"
    from preflight.engine import Checks
    ch = Checks(rules["methods"]["screenprint"], rules["customer_common"])
    item = ch.add("clipping_masks", "fail", "Found 2.")
    assert item["customer"] and item["detail"].endswith(f'For the customer: "{item["customer"]}"')
    assert "customer" not in ch.add("clipping_masks", "pass", "None found.")
    assert ch.add("multi_artboard", "attention", "2 pages.")["customer"].startswith("Your file has more than one")
