"""Run every synthetic sample and compare to the expected outcome.

    cd service && python tests/make_samples.py && python -m pytest tests -q
Vision is off here so tests are free and repeatable.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from preflight.engine import run_preflight  # noqa: E402

S = Path(__file__).parent / "samples"

# file, method, size, expected verdict, {check_id: expected status}
CASES = [
    ("sp_good.svg", "screenprint", "box_4x4", "pass", {"max_colours": "pass", "min_line_weight": "pass"}),
    ("sp_bad.svg", "screenprint", "wide_12", "fail", {
        "clipping_masks": "fail", "pattern_fills": "fail", "no_transparency": "fail",
        "max_colours": "fail", "gradients": "attention", "min_line_weight": "fail"}),
    ("sp_bad.pdf", "screenprint", "wide_12", "fail", {
        "clipping_masks": "fail", "pattern_fills": "fail", "no_transparency": "fail",
        "gradients": "attention", "min_line_weight": "fail"}),
    ("sp_bad_pdfcompat.ai", "dtf", "box_4x4", "fail", {"clipping_masks": "fail", "pattern_fills": "fail"}),
    ("no_pdf_compat.ai", "screenprint", "box_4x4", "cannot_check", {"ai_pdf_compat": "cannot_check"}),
    ("thin_line.eps", "screenprint", "box_4x4", "fail", {"min_line_weight": "fail"}),
    ("sp_good.svg", "dtf", "wide_12", "pass", {"min_resolution": "pass"}),
    ("dtf_good.png", "dtf", "wide_12", "pass", {
        "min_resolution": "pass", "has_background": "pass", "large_semi_transparent_area": "pass",
        "out_of_gamut": "pass"}),
    ("dtf_problems.png", "dtf", "wide_12", "fail", {
        "min_resolution": "fail", "large_semi_transparent_area": "attention", "out_of_gamut": "attention"},
     {"target_width_in": 12}),
    # same file with no size entered: checked at its own 300 DPI size, so resolution passes
    ("dtf_problems.png", "dtf", "wide_12", "attention", {
        "min_resolution": "pass", "large_semi_transparent_area": "attention", "out_of_gamut": "attention"}),
    ("white_bg.jpg", "dtf", "box_4x4", "fail", {"has_background": "fail"}),
    ("dtf_good.png", "screenprint", "box_4x4", "fail", {"is_vector": "fail"}),
    ("emb_bad.svg", "embroidery", "box_4x4", "fail", {
        "gradients": "fail", "max_colours": "fail", "min_line_width": "attention", "min_text_height": "fail"}),
    ("emb_good.svg", "embroidery", "hat", "pass", {"max_colours": "pass", "min_line_width": "pass"}),
    ("dtf_good.png", "dtf", "hat", "pass", {}),
]


CASES = [c if len(c) == 6 else (*c, {}) for c in CASES]


@pytest.mark.parametrize("fname,method,size,verdict,expect,kw", CASES,
                         ids=[f"{c[0]}-{c[1]}-{c[2]}{'-sized' if c[5] else ''}" for c in CASES])
def test_sample(fname, method, size, verdict, expect, kw):
    path = S / fname
    r = run_preflight(path.read_bytes(), fname, method, size, use_vision=False, **kw)
    statuses = {c["id"]: c["status"] for c in r["checks"]}
    for cid, want in expect.items():
        assert statuses.get(cid) == want, f"{cid}: got {statuses.get(cid)} ({next((c['detail'] for c in r['checks'] if c['id'] == cid), '')})"
    assert r["verdict"] == verdict, f"verdict {r['verdict']}: {[(c['id'], c['status'], c['detail']) for c in r['checks'] if c['status'] != 'pass']}"


def test_size_not_allowed():
    with pytest.raises(ValueError):
        run_preflight((S / "sp_good.svg").read_bytes(), "sp_good.svg", "screenprint", "hat", use_vision=False)


def _run(fname, method, size, **kw):
    return run_preflight((S / fname).read_bytes(), fname, method, size, use_vision=False, **kw)


def test_large_art_is_reduced_to_fit():
    r = _run("dtf_good.png", "dtf", "box_4x4")          # 12" x 8" at 300 DPI
    assert r["final_size_in"] == {"w": 4.0, "h": 2.67} and r["sizing"]["basis"] == "reduced"
    r = _run("emb_good.svg", "embroidery", "hat")        # 5.28" artboard
    assert r["final_size_in"]["h"] <= 2.5 and r["final_size_in"]["w"] <= 4.0


def test_never_enlarged_without_a_size():
    r = _run("dtf_problems.png", "dtf", "wide_12")       # 1200 px = 4" at 300 DPI
    assert r["final_size_in"]["w"] <= 4.0 and r["sizing"]["basis"] == "artwork"
    r = _run("sp_good.svg", "screenprint", "wide_12")    # 400 pt = 5.56" artboard
    assert r["final_size_in"]["w"] == 5.56 and r["sizing"]["basis"] == "artwork"


def test_entered_size_is_used():
    r = _run("sp_good.svg", "screenprint", "wide_12", target_width_in=9)
    assert r["final_size_in"]["w"] == 9.0 and r["sizing"]["basis"] == "entered"
    r = _run("emb_good.svg", "embroidery", "hat", target_height_in=2)
    assert r["final_size_in"]["h"] == 2.0


def test_entered_size_must_fit_option():
    with pytest.raises(ValueError):
        _run("sp_good.svg", "screenprint", "box_4x4", target_width_in=6)
    with pytest.raises(ValueError):
        _run("emb_good.svg", "embroidery", "hat", target_width_in=4)   # square art: 4" tall > 2.5"


def test_magenta_background_left_out():
    # Affinity-style export: white 300x100 pt art on a magenta rectangle far bigger than the page
    r = _run("bg_magenta.svg", "embroidery", "box_4x4")
    st = {c["id"]: c for c in r["checks"]}
    assert st["has_background"]["status"] == "pass" and "#ff4bff" in st["has_background"]["detail"]
    assert abs(r["final_size_in"]["w"] / r["final_size_in"]["h"] - 3.0) < 0.05   # the art, not the page
    assert st["loose_crop"]["status"] == "pass"
    assert "magenta" not in str(st["max_colours"]["detail"]) and st["max_colours"]["status"] == "pass"


def test_rounded_artboard_sized_square_is_art():
    r = _run("sp_good.svg", "screenprint", "box_4x4")
    assert "has_background" not in {c["id"] for c in r["checks"]}


def test_artboard_sized_rectangle_is_background_and_white_measured():
    # Matt, 2026-12-11: a plain rectangle exactly filling the artboard is the garment colour.
    # Line weight is measured per ink, so the thin black line cutting the white circle is seen
    # as a gap, and the white measured on its own.
    r = _run("sp_on_black.svg", "screenprint", "box_4x4")
    st = {c["id"]: c for c in r["checks"]}
    assert st["has_background"]["status"] == "attention" and "#000000" in st["has_background"]["detail"]
    assert st["max_colours"]["detail"].startswith("1 colour")


def test_checkerboard_and_shading_fail_embroidery():
    r = _run("checker_shaded.png", "embroidery", "box_4x4")
    st = {c["id"]: c["status"] for c in r["checks"]}
    assert st["fake_transparency"] == "fail" and st["shading"] == "fail" and r["verdict"] == "fail"
    assert abs(r["final_size_in"]["w"] / r["final_size_in"]["h"] - 900 / 500) < 0.05   # badge only


def test_flat_raster_passes_shading():
    r = _run("dtf_good.png", "embroidery", "box_4x4")
    assert {c["id"]: c["status"] for c in r["checks"]}.get("shading") == "pass"
