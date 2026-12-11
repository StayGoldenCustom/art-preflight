"""Generate synthetic test artwork with known problems into tests/samples/.

These prove each check fires. They don't replace real customer files: the
calibration set from Matt is what sets the final thresholds.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pikepdf
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).parent / "samples"


def svg(name, body, w=400, h=400):
    (OUT / name).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}pt" height="{h}pt" viewBox="0 0 {w} {h}">{body}</svg>')


def main():
    OUT.mkdir(exist_ok=True)

    # 0. "Transparent" PNG that's really a checkerboard picture, with a shaded (gradient) badge
    w, h = 1200, 700
    yy, xx = np.mgrid[0:h, 0:w]
    checker = np.where(((yy // 20) + (xx // 20)) % 2 == 0, 204, 153).astype(np.uint8)
    arr = np.dstack([checker, checker, checker, np.full((h, w), 255, np.uint8)])
    inside = ((xx - 600) / 450.0) ** 2 + ((yy - 350) / 250.0) ** 2 < 1
    shade = (40 + 180 * (xx - 150) / 900.0).clip(0, 255).astype(np.uint8)
    arr[inside] = np.dstack([shade, (shade * 0.6).astype(np.uint8), 255 - shade,
                             np.full((h, w), 255, np.uint8)])[inside]
    Image.fromarray(arr, "RGBA").save(OUT / "checker_shaded.png")

    # 1. Clean 2-colour vector logo: should pass screen print
    # (rounded corners: an artboard-sized plain rectangle is now read as background)
    svg("sp_good.svg", """
      <rect x="0" y="0" width="400" height="400" rx="40" fill="#1b2a49"/>
      <circle cx="200" cy="200" r="140" fill="#f2b705"/>
      <rect x="120" y="180" width="160" height="40" fill="#1b2a49"/>""")

    # 1a. White art on an artboard-sized black rectangle (the shirt colour), with a near-black
    # #231F20 detail that matches the shirt and isn't an extra ink
    svg("sp_on_black.svg", """
      <rect x="0" y="0" width="400" height="400" fill="#000000"/>
      <circle cx="200" cy="200" r="150" fill="#ffffff"/>
      <rect x="140" y="180" width="120" height="40" fill="#231f20"/>
      <rect x="60" y="196" width="280" height="2" fill="#000000"/>""")

    # 1b. Affinity-style export: white art on a huge magenta garment stand-in, 2:1 art in a square viewBox
    svg("bg_magenta.svg", """
      <rect x="-3000" y="-3000" width="9000" height="9000" fill="#ff4bff"/>
      <rect x="50" y="150" width="300" height="100" rx="30" fill="#ffffff"/>
      <circle cx="200" cy="200" r="30" fill="#ff4bff"/>""")

    # 2. Vector with every screen print problem
    svg("sp_bad.svg", """
      <defs>
        <clipPath id="c"><circle cx="200" cy="200" r="120"/></clipPath>
        <pattern id="p" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="10" cy="10" r="5" fill="#e63946"/></pattern>
        <linearGradient id="g"><stop offset="0" stop-color="#457b9d"/><stop offset="1" stop-color="#a8dadc"/></linearGradient>
      </defs>
      <rect x="0" y="0" width="400" height="400" fill="url(#g)"/>
      <g clip-path="url(#c)"><rect x="50" y="50" width="300" height="300" fill="#2a9d8f"/></g>
      <rect x="20" y="300" width="120" height="80" fill="url(#p)"/>
      <rect x="250" y="20" width="120" height="80" fill="#e76f51" fill-opacity="0.5"/>
      <line x1="10" y1="390" x2="390" y2="390" stroke="#264653" stroke-width="0.3"/>
      <rect x="150" y="20" width="20" height="20" fill="#ff00ff"/>
      <rect x="180" y="20" width="20" height="20" fill="#00ff00"/>
      <rect x="210" y="20" width="20" height="20" fill="#ffffff"/>
      <rect x="150" y="50" width="20" height="20" fill="#000000"/>
      <rect x="180" y="50" width="20" height="20" fill="#0000ff"/>""")

    # 3. Same problems as a hand-written PDF (Illustrator-style operators). Also saved as .ai
    pdf = pikepdf.new()
    content = b"""
q 0 0 400 400 re W n
q /GS1 gs 1 0 0 rg 50 50 100 100 re f Q
q 120 120 80 80 re W n 0 0 1 rg 100 100 200 200 re f Q
q /Pattern cs /P1 scn 220 220 100 100 re f Q
q /Sh1 sh Q
q 0.2 w 0 0 0 RG 20 380 m 380 380 l S Q
Q
"""
    tile = pikepdf.Stream(pdf, b"0 1 0 rg 0 0 5 5 re f")
    tile.Type, tile.PatternType, tile.PaintType, tile.TilingType = pikepdf.Name.Pattern, 1, 1, 1
    tile.BBox, tile.XStep, tile.YStep = [0, 0, 10, 10], 10, 10
    tile.Resources = pikepdf.Dictionary()
    shading = pikepdf.Dictionary(ShadingType=2, ColorSpace=pikepdf.Name.DeviceRGB, Coords=[0, 0, 400, 0],
                                 Function=pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=[1, 1, 0], C1=[0, 1, 1], N=1))
    page = pikepdf.Dictionary(
        Type=pikepdf.Name.Page, MediaBox=[0, 0, 400, 400],
        Contents=pikepdf.Stream(pdf, content),
        Resources=pikepdf.Dictionary(
            ExtGState=pikepdf.Dictionary(GS1=pikepdf.Dictionary(Type=pikepdf.Name.ExtGState, ca=0.4)),
            Pattern=pikepdf.Dictionary(P1=tile),
            Shading=pikepdf.Dictionary(Sh1=shading)))
    pdf.pages.append(pikepdf.Page(page))
    pdf.save(OUT / "sp_bad.pdf")
    (OUT / "sp_bad_pdfcompat.ai").write_bytes((OUT / "sp_bad.pdf").read_bytes())

    # 4. AI saved without PDF compatibility
    (OUT / "no_pdf_compat.ai").write_bytes(b"%!PS-Adobe-3.0\n%%Creator: Adobe Illustrator(R) 28.0\n%%EndComments\n")

    # 5. EPS with a hairline
    (OUT / "thin_line.eps").write_text("""%!PS-Adobe-3.0 EPSF-3.0
%%BoundingBox: 0 0 300 300
0 0 1 setrgbcolor 50 50 200 200 rectfill
0.1 setlinewidth 1 0 0 setrgbcolor 10 290 moveto 290 290 lineto stroke
showpage
""")

    # 6. Good DTF raster: transparent bg, crisp shapes, 3600 px wide (300 DPI at 12")
    img = Image.new("RGBA", (3600, 2400), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, 2400, 2400], fill=(200, 30, 40, 255))
    d.rectangle([2000, 600, 3599, 1800], fill=(20, 60, 140, 255))
    img.save(OUT / "dtf_good.png")

    # 7. Problem DTF raster: low res, big soft glow, neon green
    img = Image.new("RGBA", (1200, 800), (0, 0, 0, 0))
    glow = Image.new("L", (1200, 800), 0)
    ImageDraw.Draw(glow).ellipse([100, 100, 1100, 700], fill=150)
    glow = glow.filter(ImageFilter.GaussianBlur(60))
    smoke = Image.new("RGBA", (1200, 800), (230, 230, 230, 0))
    smoke.putalpha(glow)
    img.alpha_composite(smoke)
    ImageDraw.Draw(img).rectangle([400, 300, 800, 500], fill=(57, 255, 20, 255))  # neon green
    img.save(OUT / "dtf_problems.png")

    # 8. JPG with white background
    img = Image.new("RGB", (3600, 3600), (255, 255, 255))
    ImageDraw.Draw(img).ellipse([400, 400, 3200, 3200], fill=(10, 10, 10))
    img.save(OUT / "white_bg.jpg", quality=95)

    # 9. Embroidery problems: gradient, thin lines, tiny text, 10 colours
    colours = ["#e63946", "#f1faee", "#a8dadc", "#457b9d", "#1d3557", "#2a9d8f", "#e9c46a", "#f4a261", "#264653", "#8338ec"]
    blocks = "".join(f'<rect x="{20 + i * 36}" y="20" width="30" height="30" fill="{c}"/>' for i, c in enumerate(colours))
    svg("emb_bad.svg", f"""
      <defs><radialGradient id="g"><stop offset="0" stop-color="#ffbe0b"/><stop offset="1" stop-color="#fb5607"/></radialGradient></defs>
      <circle cx="200" cy="220" r="120" fill="url(#g)"/>
      {blocks}
      <line x1="20" y1="380" x2="380" y2="380" stroke="#000" stroke-width="1.5"/>
      <text x="20" y="370" font-size="9" font-family="Arial" fill="#000">EST. 1998 HUNTER RIVER</text>""")

    # 10. Clean embroidery logo: bold shapes, 3 colours
    svg("emb_good.svg", """
      <circle cx="200" cy="200" r="190" fill="#1d3557"/>
      <circle cx="200" cy="200" r="150" fill="#f1faee"/>
      <rect x="110" y="160" width="180" height="80" fill="#e63946"/>""")

    print("Wrote samples to", OUT)


if __name__ == "__main__":
    main()
