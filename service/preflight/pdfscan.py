"""Walk a PDF page's content stream and report what's in the artwork.

Covers AI files saved with PDF compatibility, PDFs, and EPS/SVG once converted
to PDF. Reports: stroke widths, fill/stroke colours, transparency, clipping
masks, pattern fills, gradients (shadings), placed images and live text.

Coordinates in the report are PDF user space (points, y up) relative to the
page's CropBox, which for Illustrator files is the artboard.
"""
from __future__ import annotations

import io
import math
from dataclasses import dataclass, field

import numpy as np
import pikepdf

IDENTITY = np.eye(3)
FILL_OPS = {"f", "F", "f*", "B", "B*", "b", "b*"}
STROKE_OPS = {"S", "s", "B", "B*", "b", "b*"}
PAINT_OPS = FILL_OPS | STROKE_OPS | {"n"}
TEXT_SHOW_OPS = {"Tj", "TJ", "'", '"'}


def _mat(vals) -> np.ndarray:
    a, b, c, d, e, f = (float(v) for v in vals)
    return np.array([[a, b, 0.0], [c, d, 0.0], [e, f, 1.0]])


def _scale(m: np.ndarray) -> float:
    """Average linear scale of a transform (sqrt of |det|)."""
    return math.sqrt(abs(m[0, 0] * m[1, 1] - m[0, 1] * m[1, 0]))


def _tx(pts, m):
    if not pts:
        return []
    arr = np.hstack([np.array(pts, dtype=float), np.ones((len(pts), 1))]) @ m
    return [(float(x), float(y)) for x, y in arr[:, :2]]


def _bbox(pts):
    if not pts:
        return None
    xs, ys = zip(*pts)
    return (min(xs), min(ys), max(xs), max(ys))


@dataclass
class GState:
    ctm: np.ndarray = field(default_factory=lambda: IDENTITY.copy())
    line_width: float = 1.0
    fill_alpha: float = 1.0
    stroke_alpha: float = 1.0
    soft_mask: bool = False
    blend: str = "Normal"
    fill_cs: str = "DeviceGray"
    stroke_cs: str = "DeviceGray"
    fill_key: str | None = "gray:0.00"
    stroke_key: str | None = "gray:0.00"
    fill_pattern: str | None = None  # 'tiling' | 'shading'
    stroke_pattern: str | None = None
    font_size: float = 0.0
    text_render: int = 0

    def copy(self) -> "GState":
        g = GState(**{k: v for k, v in self.__dict__.items()})
        g.ctm = self.ctm.copy()
        return g


@dataclass
class ScanResult:
    page_box: tuple  # x0, y0, x1, y1 in PDF points
    page_count: int = 1
    strokes: list = field(default_factory=list)       # (effective_width_pt, bbox)
    colours: dict = field(default_factory=dict)       # key -> rough RGB tuple or None for spot
    stroke_info: list = field(default_factory=list)   # parallel to strokes: (also_filled, colour_key)
    colour_uses: dict = field(default_factory=dict)   # key -> {'fill', 'stroke'}
    fill_boxes: list = field(default_factory=list)    # (bbox, colour key) of every filled path
    transparency: list = field(default_factory=list)  # (reason, bbox)
    clips: list = field(default_factory=list)         # bbox
    pattern_fills: list = field(default_factory=list) # bbox
    gradients: list = field(default_factory=list)     # bbox or None
    images: list = field(default_factory=list)        # dict(px_w, px_h, placed_w_pt, placed_h_pt, has_alpha, bbox)
    text_sizes: list = field(default_factory=list)    # effective font size pt
    notes: list = field(default_factory=list)


def _colour_key(cs: str, vals: list[float], res_cs_info: dict) -> tuple[str, tuple | None]:
    """Return (key, approx_rgb). Spot colours key by name, so tints share an ink."""
    info = res_cs_info.get(cs)
    if info and info[0] == "spot":
        return f"spot:{info[1]}", None
    base = info[1] if info and info[0] == "base" else cs
    if base in ("DeviceGray", "CalGray") or len(vals) == 1:
        g = vals[0] if vals else 0.0
        return f"gray:{g:.2f}", (g, g, g)
    if base in ("DeviceCMYK",) or len(vals) == 4:
        c, m, y, k = (vals + [0, 0, 0, 0])[:4]
        rgb = ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
        return "cmyk:" + ",".join(f"{v:.2f}" for v in (c, m, y, k)), rgb
    r, g, b = (vals + [0, 0, 0])[:3]
    return f"rgb:{r:.2f},{g:.2f},{b:.2f}", (r, g, b)


class _Walker:
    def __init__(self, page_box, out: ScanResult):
        self.page_box = page_box
        self.page_area = (page_box[2] - page_box[0]) * (page_box[3] - page_box[1])
        self.out = out

    # -- resources helpers -------------------------------------------------
    @staticmethod
    def _get(res, cat, name):
        try:
            d = res.get(cat)
            return d.get(name) if d is not None else None
        except Exception:
            return None

    def _cs_info(self, res) -> dict:
        info = {}
        try:
            d = res.get("/ColorSpace")
            if d is None:
                return info
            for k in d.keys():
                v = d[k]
                key = str(k).lstrip("/")
                if isinstance(v, pikepdf.Array) and len(v):
                    kind = str(v[0]).lstrip("/")
                    if kind == "Separation":
                        info[key] = ("spot", str(v[1]).lstrip("/"))
                    elif kind == "DeviceN":
                        info[key] = ("spot", "+".join(str(n).lstrip("/") for n in v[1]))
                    elif kind == "Pattern":
                        info[key] = ("pattern", None)
                    elif kind == "ICCBased":
                        n = int(v[1].get("/N", 3))
                        info[key] = ("base", {1: "DeviceGray", 3: "DeviceRGB", 4: "DeviceCMYK"}.get(n, "DeviceRGB"))
                    elif kind == "Indexed":
                        info[key] = ("base", "DeviceRGB")
                    else:
                        info[key] = ("base", kind)
                else:
                    info[key] = ("base", str(v).lstrip("/"))
        except Exception:
            pass
        return info

    def _is_pattern_cs(self, cs: str, cs_info: dict) -> bool:
        return cs == "Pattern" or (cs_info.get(cs, (None,))[0] == "pattern")

    def _pattern_type(self, res, name) -> str | None:
        pat = self._get(res, "/Pattern", name)
        if pat is None:
            return None
        try:
            return "tiling" if int(pat.get("/PatternType", 1)) == 1 else "shading"
        except Exception:
            return None

    # -- main walk ---------------------------------------------------------
    def walk(self, owner, res, gs: GState, depth: int = 0):
        if depth > 12 or res is None:
            return
        cs_info = self._cs_info(res)
        stack: list[GState] = []
        path_pts: list = []
        path_ops: list = []
        pending_clip = False
        text_m = IDENTITY.copy()
        line_m = IDENTITY.copy()
        leading = 0.0

        try:
            instructions = pikepdf.parse_content_stream(owner)
        except Exception as e:  # damaged stream
            self.out.notes.append(f"Could not read part of the file ({e.__class__.__name__}).")
            return

        for operands, op in instructions:
            op = str(op)
            try:
                if op == "q":
                    stack.append(gs.copy())
                elif op == "Q":
                    if stack:
                        gs = stack.pop()
                elif op == "cm":
                    gs.ctm = _mat(operands) @ gs.ctm
                elif op == "w":
                    gs.line_width = float(operands[0])
                elif op == "gs":
                    egs = self._get(res, "/ExtGState", operands[0])
                    if egs is not None:
                        if "/CA" in egs:
                            gs.stroke_alpha = float(egs["/CA"])
                        if "/ca" in egs:
                            gs.fill_alpha = float(egs["/ca"])
                        if "/LW" in egs:
                            gs.line_width = float(egs["/LW"])
                        if "/SMask" in egs:
                            gs.soft_mask = str(egs["/SMask"]) != "/None"
                        if "/BM" in egs:
                            bm = egs["/BM"]
                            bm = bm[0] if isinstance(bm, pikepdf.Array) else bm
                            gs.blend = str(bm).lstrip("/")
                # colour spaces and colours
                elif op in ("cs", "CS"):
                    name = str(operands[0]).lstrip("/")
                    if op == "cs":
                        gs.fill_cs, gs.fill_pattern = name, None
                    else:
                        gs.stroke_cs, gs.stroke_pattern = name, None
                elif op in ("sc", "scn", "SC", "SCN"):
                    fill = op in ("sc", "scn")
                    cs = gs.fill_cs if fill else gs.stroke_cs
                    if self._is_pattern_cs(cs, cs_info) and operands and isinstance(operands[-1], pikepdf.Name):
                        ptype = self._pattern_type(res, operands[-1])
                        if fill:
                            gs.fill_pattern, gs.fill_key = ptype, None
                        else:
                            gs.stroke_pattern, gs.stroke_key = ptype, None
                    else:
                        vals = [float(v) for v in operands if not isinstance(v, pikepdf.Name)]
                        key, rgb = _colour_key(cs, vals, cs_info)
                        self._rgb_cache[key] = rgb
                        if fill:
                            gs.fill_key, gs.fill_pattern = key, None
                        else:
                            gs.stroke_key, gs.stroke_pattern = key, None
                elif op in ("g", "G", "rg", "RG", "k", "K"):
                    vals = [float(v) for v in operands]
                    cs = {"g": "DeviceGray", "G": "DeviceGray", "rg": "DeviceRGB", "RG": "DeviceRGB",
                          "k": "DeviceCMYK", "K": "DeviceCMYK"}[op]
                    key, rgb = _colour_key(cs, vals, {})
                    self._rgb_cache[key] = rgb
                    if op.islower():
                        gs.fill_cs, gs.fill_key, gs.fill_pattern = cs, key, None
                    else:
                        gs.stroke_cs, gs.stroke_key, gs.stroke_pattern = cs, key, None
                # path construction
                elif op == "m" or op == "l":
                    path_pts.append((float(operands[0]), float(operands[1])))
                    path_ops.append(op)
                elif op in ("c", "v", "y"):
                    vals = [float(v) for v in operands]
                    path_pts.extend([(vals[i], vals[i + 1]) for i in range(0, len(vals), 2)])
                    path_ops.append(op)
                elif op == "re":
                    x, y, w, h = (float(v) for v in operands)
                    path_pts.extend([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
                    path_ops.append("re")
                elif op == "h":
                    path_ops.append("h")
                elif op in ("W", "W*"):
                    pending_clip = True
                elif op in PAINT_OPS:
                    pts = _tx(path_pts, gs.ctm)
                    bbox = _bbox(pts)
                    if pending_clip and bbox:
                        self._record_clip(path_ops, bbox)
                    pending_clip = False
                    if op in FILL_OPS and bbox:
                        self._record_paint(gs, bbox, fill=True)
                        self.out.fill_boxes.append((bbox, gs.fill_key))
                    if op in STROKE_OPS and bbox:
                        self._record_paint(gs, bbox, fill=False)
                        eff = gs.line_width * _scale(gs.ctm)
                        self.out.strokes.append((eff, bbox))
                        self.out.stroke_info.append((op in FILL_OPS, gs.stroke_key))
                    path_pts, path_ops = [], []
                elif op == "sh":
                    self.out.gradients.append(None)
                elif op == "Do":
                    self._do_xobject(res, operands[0], gs, depth)
                elif op == "INLINE IMAGE":
                    self._record_image(None, None, gs, False)
                # text
                elif op == "BT":
                    text_m, line_m = IDENTITY.copy(), IDENTITY.copy()
                elif op == "Tf":
                    gs.font_size = float(operands[1])
                elif op == "Tr":
                    gs.text_render = int(operands[0])
                elif op == "TL":
                    leading = float(operands[0])
                elif op == "Tm":
                    text_m = _mat(operands)
                    line_m = text_m.copy()
                elif op in ("Td", "TD"):
                    tx, ty = float(operands[0]), float(operands[1])
                    if op == "TD":
                        leading = -ty
                    line_m = np.array([[1, 0, 0], [0, 1, 0], [tx, ty, 1]]) @ line_m
                    text_m = line_m.copy()
                elif op == "T*":
                    line_m = np.array([[1, 0, 0], [0, 1, 0], [0, -leading, 1]]) @ line_m
                    text_m = line_m.copy()
                elif op in TEXT_SHOW_OPS:
                    if gs.text_render != 3:  # 3 = invisible
                        m = text_m @ gs.ctm
                        eff = gs.font_size * _scale(m)
                        if eff > 0:
                            self.out.text_sizes.append(eff)
                        origin = _tx([(0, 0)], m)[0]
                        bbox = (origin[0], origin[1], origin[0] + eff, origin[1] + eff)
                        if gs.text_render in (0, 2, 4, 6):
                            self._record_paint(gs, bbox, fill=True)
                        if gs.text_render in (1, 2, 5, 6):
                            self._record_paint(gs, bbox, fill=False)
            except Exception as e:
                self.out.notes.append(f"Skipped an unreadable instruction ({op}: {e.__class__.__name__}).")

    def _record_clip(self, path_ops, bbox):
        x0, y0, x1, y1 = bbox
        px0, py0, px1, py1 = self.page_box
        covers_page = (x0 <= px0 + 1 and y0 <= py0 + 1 and x1 >= px1 - 1 and y1 >= py1 - 1)
        area = max(0.0, (x1 - x0)) * max(0.0, (y1 - y0))
        simple_rect = path_ops in (["re"], ["re", "h"])
        if simple_rect and (covers_page or area >= 0.98 * self.page_area):
            return  # artboard / page clip that Illustrator writes on export
        self.out.clips.append(bbox)

    def _record_paint(self, gs: GState, bbox, fill: bool):
        alpha = gs.fill_alpha if fill else gs.stroke_alpha
        pattern = gs.fill_pattern if fill else gs.stroke_pattern
        key = gs.fill_key if fill else gs.stroke_key
        if alpha < 0.99:  # 99%+ is an Illustrator rounding leftover; prints solid
            self.out.transparency.append((f"{'fill' if fill else 'stroke'} opacity {round(alpha * 100)}%", bbox))
        if gs.soft_mask:
            self.out.transparency.append(("opacity mask", bbox))
        if gs.blend not in ("Normal", "Compatible"):
            self.out.transparency.append((f"blend mode {gs.blend}", bbox))
        if pattern == "tiling":
            self.out.pattern_fills.append(bbox)
        elif pattern == "shading":
            self.out.gradients.append(bbox)
        elif key:
            self.out.colours[key] = self._rgb_cache.get(key)
            self.out.colour_uses.setdefault(key, set()).add('fill' if fill else 'stroke')

    def _record_image(self, xobj, bbox, gs: GState, has_alpha: bool):
        m = gs.ctm
        w_pt = math.hypot(m[0, 0], m[0, 1])
        h_pt = math.hypot(m[1, 0], m[1, 1])
        px_w = int(xobj.get("/Width", 0)) if xobj is not None else 0
        px_h = int(xobj.get("/Height", 0)) if xobj is not None else 0
        self.out.images.append(dict(px_w=px_w, px_h=px_h, placed_w_pt=w_pt, placed_h_pt=h_pt,
                                    has_alpha=has_alpha, bbox=bbox))

    def _do_xobject(self, res, name, gs: GState, depth):
        xobj = self._get(res, "/XObject", name)
        if xobj is None:
            return
        subtype = str(xobj.get("/Subtype", ""))
        if subtype == "/Image":
            bbox = _bbox(_tx([(0, 0), (1, 0), (1, 1), (0, 1)], gs.ctm))
            has_alpha = "/SMask" in xobj or "/Mask" in xobj
            self._record_image(xobj, bbox, gs, has_alpha)
            if xobj.get("/ImageMask", False):
                self._record_paint(gs, bbox, fill=True)
        elif subtype == "/Form":
            inner = gs.copy()
            if "/Matrix" in xobj:
                inner.ctm = _mat(xobj["/Matrix"]) @ inner.ctm
            group = xobj.get("/Group")
            if group is not None and "/SMask" in group:
                inner.soft_mask = True
            sub_res = xobj.get("/Resources", res)
            self.walk(xobj, sub_res, inner, depth + 1)


def scan_pdf(pdf_bytes: bytes, page_index: int = 0) -> ScanResult:
    pdf = pikepdf.open(io.BytesIO(pdf_bytes))
    page = pdf.pages[page_index]
    box = page.obj.get("/CropBox", page.obj.get("/MediaBox"))
    x0, y0, x1, y1 = (float(v) for v in box)
    page_box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    out = ScanResult(page_box=page_box, page_count=len(pdf.pages))
    walker = _Walker(page_box, out)
    walker._rgb_cache = {"gray:0.00": (0.0, 0.0, 0.0)}  # PDF default paint is black
    walker.walk(page, page.resources, GState())
    return out
