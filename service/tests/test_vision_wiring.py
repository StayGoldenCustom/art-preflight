"""Check the Claude review is wired in correctly, using a fake client (no API call)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from preflight import vision  # noqa: E402
from preflight.engine import run_preflight  # noqa: E402

S = Path(__file__).parent / "samples"


class FakeMessages:
    def __init__(self, payload, stop="end_turn"):
        self.payload, self.stop, self.calls = payload, stop, []

    def create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason=self.stop,
                               content=[SimpleNamespace(type="text", text=json.dumps(self.payload))])


def _fake(monkeypatch, payload, stop="end_turn"):
    msgs = FakeMessages(payload, stop)
    monkeypatch.setattr(vision, "enabled", lambda: True)
    monkeypatch.setattr(vision, "_client", lambda: SimpleNamespace(beta=SimpleNamespace(messages=msgs)))
    return msgs


def test_embroidery_uses_review(monkeypatch):
    msgs = _fake(monkeypatch, {"photo_realistic": True, "has_gradients": False,
                               "smallest_text_height_fraction": 0.05,
                               "fine_detail_concerns": ["thin outline around the badge"],
                               "summary": "Not ready for embroidery: it's photographic."})
    r = run_preflight((S / "emb_good.svg").read_bytes(), "emb_good.svg", "embroidery", "box_4x4")
    st = {c["id"]: c["status"] for c in r["checks"]}
    assert st["photo_detail"] == "fail"
    assert st["min_text_height"] == "fail"   # 5% of 4" = 0.2"
    assert st["fine_detail"] == "attention"
    assert r["summary"] == "Not ready for embroidery: it's photographic."
    call = msgs.calls[0]
    assert call["model"] == vision.MODEL and call["fallbacks"] == "default"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["messages"][0]["content"][0]["type"] == "image"


def test_refusal_falls_back_to_measured(monkeypatch):
    _fake(monkeypatch, {}, stop="refusal")
    r = run_preflight((S / "dtf_good.png").read_bytes(), "dtf_good.png", "dtf", "wide_12")
    assert r["verdict"] == "pass" and r["summary"].startswith("Looks ready")
