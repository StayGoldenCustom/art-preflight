"""Contact sheet per logo: preview, 4x4 marked, 10x10 marked, on mid grey, for Claude to look at."""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw
import os
O = Path(__file__).parent / os.environ.get("METHOD", "dtf") / "out"
r = json.loads((O / "results.json").read_text())
def tile(p, h=520):
    im = Image.open(O / p).convert("RGBA"); im.thumbnail((h * 2, h))
    bg = Image.new("RGBA", im.size, (128, 128, 128, 255)); bg.alpha_composite(im); return bg
for name in sys.argv[1:]:
    x = r[name]; ims = [tile(x["4x4"]["preview"])] + [tile(x[s]["marked"] or x[s]["preview"]) for s in ("4x4", "10x10")]
    W = sum(i.width for i in ims) + 40; H = max(i.height for i in ims) + 30
    sheet = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(sheet); xo = 10
    for lab, i in zip(("preview", "4x4 marked", "10x10 marked"), ims):
        sheet.paste(i, (xo, 25)); d.text((xo, 5), lab, fill="black"); xo += i.width + 10
    sheet.save(O / f"sheet__{Path(name).stem}.png"); print(O / f"sheet__{Path(name).stem}.png")
