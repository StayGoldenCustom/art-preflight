"""Highlights are pink for fail, amber for attention, and absent for pass."""
import base64, io
import numpy as np
from PIL import Image
from preflight import imaging
from preflight.engine import Checks


def _rules():
    return {"checks": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}


def _ov():
    return imaging.mask_overlay(np.ones((4, 4), bool), (40, 40))


def test_status_colours():
    c = Checks(_rules())
    c.add("a", "fail", overlay=_ov())
    c.add("b", "attention", overlay=_ov())
    c.add("c", "pass", overlay=_ov())
    assert np.asarray(c.overlays["overlay_a"])[20, 20].tolist() == list(imaging.STATUS_COLOURS["fail"])
    assert np.asarray(c.overlays["overlay_b"])[20, 20].tolist() == list(imaging.STATUS_COLOURS["attention"])
    assert "overlay_c" not in c.overlays and "highlight" not in c.items[2]


def test_marked_puts_fail_on_top():
    prev = Image.new("RGBA", (40, 40), (255, 255, 255, 255))
    out = imaging.marked(prev, [("fail", imaging.tint(_ov(), "fail")),
                                ("attention", imaging.tint(_ov(), "attention"))])
    r, g, b, _ = out.getpixel((20, 20))
    assert r > 240 and g < 100 and b > 100  # pink wins
