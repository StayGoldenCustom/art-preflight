"""The review done outside this service (Lovable AI) and merged with /preflight/apply-review."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from preflight import vision  # noqa: E402
from preflight.engine import apply_review, run_preflight  # noqa: E402

S = Path(__file__).parent / "samples"

PHOTO = {"photo_realistic": True, "has_gradients": False, "smallest_text_height_fraction": 0.05,
         "fine_detail_concerns": ["thin outline around the badge"],
         "summary": "Not ready for embroidery: it's photographic."}
CLEAN = {"photo_realistic": False, "has_gradients": False, "smallest_text_height_fraction": None,
         "fine_detail_concerns": [], "summary": "Ready for embroidery."}


@pytest.fixture(autouse=True)
def external(monkeypatch):
    monkeypatch.setenv("PREFLIGHT_REVIEWER", "external")


def _emb():
    return run_preflight((S / "emb_good.svg").read_bytes(), "emb_good.svg", "embroidery", "box_4x4")


def test_pending_review_carries_request():
    r = _emb()
    assert r["review"]["done"] is False
    req = r["review"]["request"]
    assert req["schema"] == vision.SCHEMA and req["system"] == vision.SYSTEM
    assert "mbroider" in req["prompt"] and "Photo-realistic" not in req["prompt"]
    assert r["images"]["review"].startswith("data:image/png;base64,")
    st = {c["id"]: c["status"] for c in r["checks"]}
    assert st["photo_detail"] == "not_checked" and st["fine_detail"] == "not_checked"
    json.dumps(r)  # Lovable gets it as JSON


def test_apply_review_matches_inline_review(monkeypatch):
    r = apply_review(json.loads(json.dumps(_emb())), PHOTO, reviewer="lovable-ai")
    st = {c["id"]: c["status"] for c in r["checks"]}
    assert st["photo_detail"] == "fail"
    assert st["min_text_height"] == "fail"   # 5% of 4" = 0.2", same as the Claude path
    assert st["fine_detail"] == "attention"
    assert r["verdict"] == "fail" and r["summary"] == PHOTO["summary"]
    assert r["review"] == {"done": True, "by": "lovable-ai"}
    assert "review" not in r["images"] and "preview" in r["images"]
    assert "Photo-realistic detail" not in r["skipped"]


def test_apply_review_again_replaces_not_stacks():
    first = apply_review(_emb(), PHOTO)
    again = apply_review(first, CLEAN)
    ids = [c["id"] for c in again["checks"]]
    assert ids.count("photo_detail") == 1 and ids.count("fine_detail") == 1
    st = {c["id"]: c["status"] for c in again["checks"]}
    assert st["photo_detail"] == "pass" and st["fine_detail"] == "pass"
    assert again["verdict"] != "fail"


def test_non_embroidery_review_only_sets_summary():
    r0 = run_preflight((S / "dtf_problems.png").read_bytes(), "dtf_problems.png", "dtf", "wide_12")
    r = apply_review(r0, {**CLEAN, "summary": "Check the faded areas."})
    assert [c["status"] for c in r["checks"]] == [c["status"] for c in r0["checks"]]
    assert r["verdict"] == r0["verdict"] and r["summary"] == "Check the faded areas."


@pytest.mark.parametrize("bad, msg", [
    ({**CLEAN, "photo_realistic": "no"}, "true or false"),
    ({k: v for k, v in CLEAN.items() if k != "summary"}, "missing"),
    ({**CLEAN, "smallest_text_height_fraction": 3}, "0 to 1"),
    ({**CLEAN, "fine_detail_concerns": "thin lines"}, "list"),
])
def test_bad_review_rejected(bad, msg):
    with pytest.raises(ValueError, match=msg):
        apply_review(_emb(), bad)


def test_cannot_check_passes_through():
    r = {"verdict": "cannot_check", "summary": "x", "method": "dtf"}
    assert apply_review(r, CLEAN) is r


def test_no_key_means_no_claude_call(monkeypatch):
    monkeypatch.setenv("PREFLIGHT_REVIEWER", "auto")  # default on Cloud Run
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(vision, "_client", lambda: (_ for _ in ()).throw(AssertionError("called Claude")))
    assert _emb()["review"]["done"] is False


def test_hatching_from_review_fails_embroidery():
    r = apply_review(_emb(), dict(CLEAN, has_hatching=True))
    c = next(c for c in r["checks"] if c["id"] == "hatching")
    assert c["status"] == "fail" and "reduced" in c["detail"]


def test_older_review_without_hatching_is_not_checked():
    r = apply_review(_emb(), CLEAN)
    assert next(c for c in r["checks"] if c["id"] == "hatching")["status"] == "not_checked"


def test_photo_of_object_fails_embroidery():
    r = apply_review(_emb(), dict(CLEAN, photo_of_object=True))
    c = next(c for c in r["checks"] if c["id"] == "photo_of_object")
    assert c["status"] == "fail" and "original logo file" in c["detail"]


def test_contact_details_fail_embroidery():
    r = apply_review(_emb(), dict(CLEAN, has_contact_details=True))
    c = next(c for c in r["checks"] if c["id"] == "contact_details")
    assert c["status"] == "fail" and "Remove contact details" in c["detail"]


def test_photo_of_people_fails_embroidery():
    r = apply_review(_emb(), dict(CLEAN, photo_of_people=True))
    c = next(c for c in r["checks"] if c["id"] == "photo_of_people")
    assert c["status"] == "fail" and "can't be embroidered" in c["detail"]


def test_distressed_and_small_text_fail_embroidery():
    r = apply_review(_emb(), dict(CLEAN, has_distressed_texture=True, smallest_text_height_fraction=0.02))
    st = {c["id"]: c["status"] for c in r["checks"]}
    assert st["distressed"] == "fail" and st["min_text_height"] == "fail"
