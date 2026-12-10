"""Measure separate pieces (all colours combined) in a DTF file at 4" and 10": width, span, area."""
import sys, numpy as np
from pathlib import Path
from scipy import ndimage as ndi
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
from preflight.engine import open_art, load_rules  # noqa
from preflight import imaging  # noqa

SIZES = load_rules()["sizes"]


def pieces(path, side):
    data = Path(path).read_bytes()
    probe = open_art(Path(path).name, data, SIZES["box_4x4"], {"w": None, "h": None})
    h, w = probe.rgba.shape[:2]
    tgt = {"w": side, "h": None} if w >= h else {"w": None, "h": side}
    art = open_art(Path(path).name, data, SIZES["wide_12"], tgt)
    rgba, dpi = art.rgba, art.dpi
    f = min(1.0, 400 / dpi)
    if f < 1:
        rgba = imaging.resample_rgba(rgba, int(max(rgba.shape[:2]) * f)); dpi *= f
    m = rgba[..., 3] > 127
    pure = rgba[..., :3].min(axis=2) >= 253
    dist = ndi.distance_transform_edt(m); lab, n = ndi.label(m, np.ones((3, 3)))
    idx = np.arange(1, n + 1)
    wid = 2 * ndi.maximum(dist, lab, idx) / dpi * 72
    area = ndi.sum(m, lab, idx) / dpi ** 2
    white = ndi.mean(pure, lab, idx) >= 0.8
    objs = ndi.find_objects(lab)
    span = np.array([np.hypot(s[0].stop - s[0].start, s[1].stop - s[1].start) / dpi * 72 for s in objs])
    return wid, area, span, white


if __name__ == "__main__":
    for side in (4.0, 10.0):
        wid, area, span, white = pieces(sys.argv[1], side)
        thin = (wid < 2) & (span >= 6) & ~white
        dots = (wid < 2) & (span < 6) & ~white
        print(f"{side}\": pieces {len(wid)}, thin separate {thin.sum()}, tiny dots {dots.sum()}", flush=True)
        o = np.argsort(-area[thin])[:8]
        print("   biggest thin pieces: area sq in", np.round(area[thin][o], 4), "width pt", np.round(wid[thin][o], 2),
              "span pt", np.round(span[thin][o], 0), flush=True)
        if dots.any():
            print("   dot width pt 10/50/90%:", np.round(np.percentile(wid[dots], [10, 50, 90]), 2), flush=True)
