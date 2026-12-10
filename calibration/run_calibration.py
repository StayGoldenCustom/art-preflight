"""Embroidery calibration: run each customer file through preflight at the size it was
actually sewn (read from its DST), render the DST stitches, and save a side-by-side
image plus a results table.

    python run_calibration.py <incoming folder> <output folder>
"""
from __future__ import annotations

import base64
import copy
import io
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
from preflight.engine import load_rules, run_preflight  # noqa: E402


def read_dst(path: Path):
    data = path.read_bytes()
    head = data[:512].decode("latin-1")
    h = dict(re.findall(r"(LA|ST|CO|\+X|-X|\+Y|-Y):\s*([^\r]*?)\s*\r", head))
    x = y = 0
    blocks, cur = [], []
    for i in range(512, len(data) - 2, 3):
        b0, b1, b2 = data[i], data[i + 1], data[i + 2]
        if b2 == 0xF3:
            break
        dx = (((b0 & 1) - ((b0 >> 1) & 1)) + 9 * (((b0 >> 2) & 1) - ((b0 >> 3) & 1))
              + 3 * ((b1 & 1) - ((b1 >> 1) & 1)) + 27 * (((b1 >> 2) & 1) - ((b1 >> 3) & 1))
              + 81 * (((b2 >> 2) & 1) - ((b2 >> 3) & 1)))
        dy = ((((b0 >> 7) & 1) - ((b0 >> 6) & 1)) + 9 * (((b0 >> 5) & 1) - ((b0 >> 4) & 1))
              + 3 * (((b1 >> 7) & 1) - ((b1 >> 6) & 1)) + 27 * (((b1 >> 5) & 1) - ((b1 >> 4) & 1))
              + 81 * (((b2 >> 5) & 1) - ((b2 >> 4) & 1)))
        x, y = x + dx, y + dy
        if (b2 & 0xC3) == 0xC3:          # colour change
            if cur:
                blocks.append(cur)
            cur = []
        elif (b2 & 0x83) == 0x83:        # jump: break the line
            if cur:
                blocks.append(cur)
            cur = [None, (x, y)]
        else:
            cur.append((x, y))
    if cur:
        blocks.append(cur)
    w_in = (int(h["+X"]) + int(h["-X"])) / 254
    h_in = (int(h["+Y"]) + int(h["-Y"])) / 254
    return {"stitches": int(h["ST"]), "colour_changes": int(h["CO"]), "w_in": w_in, "h_in": h_in,
            "minx": -int(h["-X"]), "maxy": int(h["+Y"]), "blocks": blocks}


COLOURS = [(30, 30, 30), (200, 40, 40), (30, 90, 200), (20, 140, 60), (210, 150, 0), (130, 50, 160), (0, 150, 160)]


def render_dst(d, px_per_in=200):
    W, H = int(d["w_in"] * px_per_in) + 20, int(d["h_in"] * px_per_in) + 20
    img = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(img)
    s = px_per_in / 254
    colour = 0
    for blk in d["blocks"]:
        pts = []
        for p in blk:
            if p is None:
                continue
            pts.append((10 + (p[0] - d["minx"]) * s, 10 + (d["maxy"] - p[1]) * s))
        if len(pts) > 1:
            dr.line(pts, fill=COLOURS[colour % len(COLOURS)], width=1)
        colour += 1
    return img


def data_uri_img(uri):
    return Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGBA")


def main(incoming: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    rules = copy.deepcopy(load_rules())
    rules["sizes"]["calib"] = {"label": "calibration", "max_w_in": 12, "max_h_in": 12,
                               "methods": ["embroidery"], "status": "calibration"}
    arts = {re.match(r"(\d{7})", f.name).group(1): f for f in incoming.iterdir()
            if re.match(r"\d{7}_", f.name)}
    rows = []
    for dst in sorted(incoming.glob("*.DST")):
        job = re.search(r"(\d{7})", dst.name).group(1)
        d = read_dst(dst)
        art = arts.get(job)
        # DetectTech: chest DST (3004768) pairs with hat art 3004771 by name only
        if art is None:
            art = next((a for k, a in arts.items() if dst.name.split("_", 1)[1][:6].lower() in a.name.lower()), None)
        row = {"job": job, "dst": dst.name, "art": art.name if art else None,
               "sewn_in": [round(d["w_in"], 2), round(d["h_in"], 2)],
               "stitches": d["stitches"], "colour_changes": d["colour_changes"]}
        dimg = render_dst(d)
        dimg.save(out / f"{job}_dst.png")
        if art:
            try:
                r = run_preflight(art.read_bytes(), art.name, "embroidery", "calib", rules, use_vision=False,
                                  target_width_in=d["w_in"])
                row.update(verdict=r["verdict"], final=r.get("final_size_in"),
                           checks={c["id"]: [c["status"], c["detail"]] for c in r["checks"]})
                prev = data_uri_img(r["images"]["preview"]) if "preview" in r["images"] else None
                for k, v in r["images"].items():
                    if k.startswith("overlay_") and prev is not None:
                        ov = data_uri_img(v).resize(prev.size)
                        prev.alpha_composite(ov)
                if prev is not None:
                    bg = Image.new("RGBA", prev.size, (150, 150, 150, 255))
                    bg.alpha_composite(prev)
                    a = bg.convert("RGB")
                    hgt = 500
                    a = a.resize((max(1, int(a.width * hgt / a.height)), hgt))
                    b = dimg.resize((max(1, int(dimg.width * hgt / dimg.height)), hgt))
                    combo = Image.new("RGB", (a.width + b.width + 20, hgt), "white")
                    combo.paste(a, (0, 0))
                    combo.paste(b, (a.width + 20, 0))
                    combo.save(out / f"{job}_compare.png")
            except Exception as e:  # keep going; report it
                row["error"] = f"{e.__class__.__name__}: {e}"
        rows.append(row)
    (out / "results.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    for r in rows:
        bad = {k: v for k, v in (r.get("checks") or {}).items() if v[0] in ("fail", "attention")}
        print(f'{r["job"]} {str(r["art"])[:34]:34s} sewn {r["sewn_in"][0]}x{r["sewn_in"][1]}  '
              f'{r.get("verdict", r.get("error"))}')
        for k, v in bad.items():
            print(f"     {v[0]:9s} {k}: {v[1][:110]}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
