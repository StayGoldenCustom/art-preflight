"""Run a preflight: open the file, normalize to print size, check, summarize."""
from __future__ import annotations

import base64
import re
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image

from . import imaging, vision
from .pdfscan import ScanResult, scan_pdf
from .svgscan import scan_svg

RULES_PATH = os.environ.get("RULES_PATH", str(Path(__file__).resolve().parents[2] / "preflight-rules.json"))
VECTOR_TYPES = {"ai", "pdf", "eps", "svg"}
RASTER_TYPES = {"png", "jpg", "jpeg", "psd"}
STATUS_RANK = {"pass": 0, "not_checked": 0, "attention": 1, "fail": 2, "cannot_check": 3}
MAX_RENDER_SIDE = 6000
LOOSE_CROP_RATIO = 0.90  # proposed: art narrower/shorter than 90% of artboard or canvas
NATIVE_RASTER_DPI = 300.0
# Rasters are analysed at no more than this DPI at final print size, like vectors (400).
# A 7000 x 8225 px PNG checked at 4" x 4" was ~2,000 DPI and ran the 2 GB service out of memory.
MAX_RASTER_DPI = 400.0
_RENDER_LOCK = threading.Lock()  # anti-aliasing is a global MuPDF setting

LABELS = {
    "ai_pdf_compat": "AI file can be read", "multi_artboard": "Artboards", "loose_crop": "Cropped tight",
    "is_vector": "Vector artwork", "vector_preferred": "File type", "min_line_weight": "Line weight", "trace_outlines": "Tracing outlines", "vectorize_source": "Image size for Vectorize",
    "no_transparency": "Transparency", "clipping_masks": "Clipping masks", "pattern_fills": "Pattern fills",
    "embedded_raster": "Placed images", "max_colours": "Colour count", "gradients": "Gradients",
    "live_text": "Fonts outlined", "min_resolution": "Resolution", "has_background": "Background",
    "edge_semi_transparency": "Soft edges", "large_semi_transparent_area": "Semi-transparent areas",
    "out_of_gamut": "Colours outside CMYK", "fine_detail": "Fine detail", "heat_box": "Large solid areas", "name_colour": "File name vs. artwork", "halftone_dots": "Halftone dots and specks", "off_white": "Off-white",
    "photo_detail": "Photo-realistic detail", "min_text_height": "Text size", "min_line_width": "Line width",
    "dense_large_area": "Large dense areas", "fake_transparency": "Fake transparent background",
    "shading": "Shading and gradients",
    "texture": "Texture and photo detail",
    "hatching": "Hatching and line shading",
    "photo_of_object": "Photo of a sign or garment",
    "contact_details": "Contact details",
    "photo_of_people": "Photos of people",
    "distressed": "Distressed texture",
    "aspect_ratio": "Long, narrow logo",
    "mixed_background": "Background around the art",
}


def load_rules(path: str = RULES_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@dataclass
class Art:
    file_type: str
    kind: str                      # vector | raster
    rgba: np.ndarray | None = None # artwork cropped to art bounds, at analysis DPI (vector) or native px (raster)
    dpi: float = 0.0               # pixels per inch of rgba at final print size
    source_dpi: float = 0.0        # raster only: the file's own DPI at final size (rgba may be reduced to MAX_RASTER_DPI)
    final_in: tuple = (0.0, 0.0)
    scale: float = 1.0             # vector: final inches per artwork inch
    size_basis: str = "artwork"    # entered | artwork | reduced
    alpha_hard: np.ndarray | None = None  # vector only: alpha rendered without anti-aliasing
    scan: ScanResult | None = None
    svg: dict | None = None
    art_bbox_pt: tuple | None = None  # PDF user-space bbox of the art (vector)
    loose_crop: bool = False
    mixed_background: bool = False  # raster: opaque edge that isn't a solid colour
    size_preset: str = ""
    long_narrow: str | None = None  # embroidery: wide/tall logo at a small size (note text)
    pages: int = 1
    live_text_cap_in: float | None = None
    background: dict | None = None  # solid background left out of the checks: {"colour": "#rrggbb", "pct": ...}  # vector: cap height of the smallest live text at print size
    notes: list = field(default_factory=list)


class CannotCheck(Exception):
    pass


# ----------------------------------------------------------------- intake
def detect_type(file_name: str, data: bytes) -> str:
    ext = Path(file_name).suffix.lower().lstrip(".")
    if ext in VECTOR_TYPES | RASTER_TYPES:
        return "jpg" if ext == "jpeg" else ext
    head = data[:16]
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"\x89PNG"):
        return "png"
    if head.startswith(b"\xff\xd8"):
        return "jpg"
    if head.startswith(b"8BPS"):
        return "psd"
    if head.startswith(b"%!PS"):
        return "eps"
    if b"<svg" in data[:2048]:
        return "svg"
    raise CannotCheck("This file type isn't supported. Send AI, PDF, EPS, SVG, PNG, JPG or PSD.")


def eps_to_pdf(data: bytes) -> bytes:
    gs = os.environ.get("GS_BIN") or shutil.which("gs") or shutil.which("gswin64c")
    if not gs:
        raise CannotCheck("EPS files can't be checked right now (Ghostscript isn't installed on the server).")
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d, "in.eps"), Path(d, "out.pdf")
        src.write_bytes(data)
        r = subprocess.run([gs, "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dQUIET", "-sDEVICE=pdfwrite",
                            "-dEPSCrop", f"-sOutputFile={dst}", str(src)], capture_output=True, timeout=120)
        if r.returncode != 0 or not dst.exists():
            raise CannotCheck("This EPS file couldn't be opened. Try exporting a PDF instead.")
        return dst.read_bytes()


def resolve_scale(w_nat: float, h_nat: float, size: dict, target: dict) -> tuple[float, str]:
    """Pick the print size to check at. Never enlarges art unless a size was entered.

    w_nat/h_nat: the art's own size in inches (vector: artboard size; raster:
    its size at 300 DPI). target: {"w": inches or None, "h": inches or None}.
    Returns (scale factor, basis) where basis is 'entered', 'artwork' or 'reduced'.
    """
    tw, th = target.get("w"), target.get("h")
    if tw or th:
        s = tw / w_nat if tw else th / h_nat
        fw, fh = w_nat * s, h_nat * s
        if fw > size["max_w_in"] + 0.01 or (size["max_h_in"] and fh > size["max_h_in"] + 0.01):
            raise ValueError(f'At {fw:.2f}" x {fh:.2f}" the art is bigger than the "{size["label"]}" option. '
                             f"Pick a larger size option or enter a smaller size.")
        return s, "entered"
    s = imaging.fit_to_box(w_nat, h_nat, size["max_w_in"], size["max_h_in"])
    return (1.0, "artwork") if s >= 1 else (s, "reduced")


def _vector_background(page):
    """A plain rectangle, drawn first, running past the page on every side: a background or a
    garment-colour stand-in, not part of the design. Returns (rgb, colour reused in the art) or None."""
    try:
        drawings = page.get_drawings()
    except Exception:
        return None
    fills = [d for d in drawings if d.get("fill") is not None]
    if not fills or fills[0] is not drawings[0]:
        return None
    first = fills[0]
    kinds = [it[0] for it in first["items"]]
    if not (kinds in (["re"], ["qu"]) or (kinds == ["l"] * 4)):
        return None
    r, pr = first["rect"], page.rect
    # It must sit behind everything else (contain all other drawings, images and text) and
    # bleed past the page edge or exactly fill the artboard.
    bleeds = r.x0 < pr.x0 - 0.5 or r.y0 < pr.y0 - 0.5 or r.x1 > pr.x1 + 0.5 or r.y1 > pr.y1 + 0.5
    # A rectangle exactly filling the artboard behind everything is usually the garment colour
    # too, so treat it as background to remove (Matt, 2026-12-11).
    fills_board = (abs(r.x0 - pr.x0) <= 1 and abs(r.y0 - pr.y0) <= 1 and abs(r.x1 - pr.x1) <= 1
                   and abs(r.y1 - pr.y1) <= 1)
    if not (bleeds or fills_board):
        return None
    others = [d["rect"] for d in drawings[1:]]
    try:
        others += [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
        others += [pymupdf.Rect(b[:4]) for b in page.get_text("blocks")]
    except Exception:
        pass
    inner = pymupdf.Rect(r.x0 - 0.5, r.y0 - 0.5, r.x1 + 0.5, r.y1 + 0.5)
    if not others or not all(inner.contains(o & pr if (o & pr).is_valid and not (o & pr).is_empty else o)
                              for o in others):
        return None
    if (first.get("fill_opacity") if first.get("fill_opacity") is not None else 1) < 0.99:
        return None
    fill = np.array(first["fill"][:3], float)
    rgb = tuple(int(round(c * 255)) for c in fill)

    def close(c):
        return c is not None and len(c) >= 3 and np.abs(np.array(c[:3], float) - fill).sum() * 255 <= 30
    reused = any(close(d.get("fill")) or close(d.get("color")) for d in drawings[1:])
    return rgb, reused


def _render_vector(pdf_bytes: bytes, size: dict, art: Art, target: dict):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    art.pages = doc.page_count
    page = doc[0]
    # find the art bounds from a quick transparent render (page coords, y down, points)
    zoom0 = min(2.0, 3000 / max(page.rect.width, page.rect.height))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom0, zoom0), alpha=True)
    rgba0 = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
    found = _vector_background(page)
    if found is not None:
        bg, reused = found
        rgba0, pct = imaging.knock_out_background(rgba0, bg, edge_only=reused)
        if pct:
            art.background = {"colour": imaging.hex_colour(bg), "rgb": bg, "edge_only": reused,
                              "pct": round(pct * 100, 1)}
    bb = imaging.alpha_bbox(rgba0[..., 3])
    if bb is None:
        raise CannotCheck("The artboard is empty. Nothing to check.")
    r0 = page.rect
    rect = pymupdf.Rect(r0.x0 + bb[0] / zoom0, r0.y0 + bb[1] / zoom0, r0.x0 + bb[2] / zoom0, r0.y0 + bb[3] / zoom0)
    art.loose_crop = art.background is None and (rect.width < LOOSE_CROP_RATIO * page.rect.width or
                                                  rect.height < LOOSE_CROP_RATIO * page.rect.height)
    w_in, h_in = rect.width / 72, rect.height / 72
    art.scale, art.size_basis = resolve_scale(w_in, h_in, size, target)
    art.final_in = (w_in * art.scale, h_in * art.scale)
    art.dpi = min(400.0, MAX_RENDER_SIDE / max(art.final_in))
    zoom = art.scale * art.dpi / 72
    with _RENDER_LOCK:
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=rect, alpha=True)
        # Second render with anti-aliasing off: any partial transparency left is
        # real (opacity, blur, soft masks), not just smoothed vector edges.
        old_aa = pymupdf.TOOLS.show_aa_level()["graphics"]
        pymupdf.TOOLS.set_aa_level(0)
        try:
            hard = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=rect, alpha=True)
        finally:
            pymupdf.TOOLS.set_aa_level(old_aa)
    art.rgba = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 4).copy()
    hard_rgba = np.frombuffer(hard.samples, np.uint8).reshape(hard.height, hard.width, 4).copy()
    if art.background:
        eo = art.background.get("edge_only", True)
        art.rgba, _ = imaging.knock_out_background(art.rgba, art.background["rgb"], min_art_frac=0, edge_only=eo)
        hard_rgba, _ = imaging.knock_out_background(hard_rgba, art.background["rgb"], min_art_frac=0, edge_only=eo)
    art.alpha_hard = hard_rgba[..., 3].copy()
    # Art bounds in PDF user space (y up), matching the scanner's page box.
    # MuPDF page coords start at the CropBox's top-left with y pointing down.
    px0, _, _, py1 = art.scan.page_box
    art.art_bbox_pt = (px0 + rect.x0, py1 - rect.y1, px0 + rect.x1, py1 - rect.y0)


def open_art(file_name: str, data: bytes, size: dict, target: dict | None = None) -> Art:
    target = target or {}
    ftype = detect_type(file_name, data)
    if ftype == "ai" and not data[:1024].lstrip().startswith(b"%PDF"):
        raise CannotCheck("ai_pdf_compat")
    if ftype in VECTOR_TYPES:
        art = Art(file_type=ftype, kind="vector")
        if ftype == "svg":
            art.svg = scan_svg(data)
            if "error" in art.svg:
                raise CannotCheck(art.svg["error"])
            pdf_bytes = pymupdf.open(stream=data, filetype="svg").convert_to_pdf()
        elif ftype == "eps":
            pdf_bytes = eps_to_pdf(data)
        else:
            pdf_bytes = data
        try:
            art.scan = scan_pdf(pdf_bytes)
        except Exception:
            raise CannotCheck("This file couldn't be opened. It may be damaged or password protected.")
        _render_vector(pdf_bytes, size, art, target)
        return art

    # raster
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        raise CannotCheck("This image couldn't be opened. It may be damaged.")
    art = Art(file_type=ftype, kind="raster")
    rgba = np.asarray(img.convert("RGBA")).copy()
    bg = imaging.find_solid_background(rgba)
    if bg is not None:
        rgba, pct = imaging.knock_out_background(rgba, bg)
        if pct:
            art.background = {"colour": imaging.hex_colour(bg), "rgb": bg, "pct": round(pct * 100, 1)}
    else:
        checker = imaging.find_checkerboard(rgba)
        if checker:
            rgba, pct = imaging.knock_out_background(rgba, checker, tol=18)
            if pct:
                art.background = {"colour": "checkerboard", "rgb": checker, "checker": True,
                                  "pct": round(pct * 100, 1)}
        else:
            art.mixed_background = imaging.mixed_background(rgba)
    bb = imaging.alpha_bbox(rgba[..., 3])
    if bb is None:
        raise CannotCheck("The image is completely transparent. Nothing to check.")
    h, w = rgba.shape[:2]
    art.loose_crop = (art.background is None and rgba[..., 3].min() < 250 and
                      ((bb[2] - bb[0]) < LOOSE_CROP_RATIO * w or (bb[3] - bb[1]) < LOOSE_CROP_RATIO * h))
    art.rgba = rgba[bb[1]:bb[3], bb[0]:bb[2]]
    ah, aw = art.rgba.shape[:2]
    # A raster file has no reliable physical size, so its own size is taken as
    # the largest it prints well (300 DPI). It is only enlarged past that if a
    # size was entered.
    w_nat, h_nat = aw / NATIVE_RASTER_DPI, ah / NATIVE_RASTER_DPI
    s, art.size_basis = resolve_scale(w_nat, h_nat, size, target)
    art.final_in = (w_nat * s, h_nat * s)
    art.dpi = art.source_dpi = aw / art.final_in[0]
    if art.dpi > MAX_RASTER_DPI:
        art.rgba = imaging.resample_rgba(art.rgba, round(max(art.final_in) * MAX_RASTER_DPI))
        art.dpi = art.rgba.shape[1] / art.final_in[0]
    return art


# ----------------------------------------------------------------- helpers
class Checks:
    def __init__(self, method_rules: dict, common_customer: dict | None = None):
        self.rules = {c["id"]: c for c in method_rules["checks"]}
        self.common_customer = common_customer or {}
        self.items: list[dict] = []
        self.overlays: dict[str, Image.Image] = {}
        self.overlay_status: dict[str, str] = {}

    def rule(self, cid):
        return self.rules.get(cid, {})

    def add(self, cid, status, detail="", fix=None, overlay=None, customer=None):
        """customer: wording the Account Executive can pass on. Defaults to the rule's "customer"
        (or customer_common for checks shared by every method); shown after the detail in quotes."""
        item = {"id": cid, "label": LABELS.get(cid, cid), "status": status, "detail": detail}
        r = self.rule(cid)
        if status in ("fail", "attention"):
            fix = fix or r.get("fix")
            if fix:
                item["fix"] = fix
            note = customer or r.get("customer") or self.common_customer.get(cid)
            if isinstance(note, str) and note:
                item["customer"] = note
                item["detail"] = f'{detail} For the customer: "{note}"'.strip()
        if overlay is not None and status in imaging.STATUS_COLOURS:
            name = f"overlay_{cid}"
            self.overlays[name] = imaging.tint(overlay, status)
            self.overlay_status[name] = status
            item["highlight"] = name
        self.items.append(item)
        return item

    def fail_or(self, cid, failed: bool, detail_fail: str, detail_pass: str = "", **kw):
        status = self.rule(cid).get("on_fail", "fail") if failed else "pass"
        msg = self.rule(cid).get("message", "")
        detail = (f"{msg} {detail_fail}".strip() if failed else detail_pass)
        return self.add(cid, status, detail, **kw)


def _pt_boxes_to_px(art: Art, boxes, preview_size):
    """Convert PDF user-space boxes to preview pixel boxes."""
    if not boxes or art.art_bbox_pt is None:
        return []
    x0a, y0a, x1a, y1a = art.art_bbox_pt
    sx = preview_size[0] / max(1e-6, (x1a - x0a))
    sy = preview_size[1] / max(1e-6, (y1a - y0a))
    out = []
    for b in boxes:
        if not b:
            continue
        bx0, by0, bx1, by1 = b
        px0, px1 = (bx0 - x0a) * sx, (bx1 - x0a) * sx
        py0, py1 = (y1a - by1) * sy, (y1a - by0) * sy
        if px1 < -5 or py1 < -5 or px0 > preview_size[0] + 5 or py0 > preview_size[1] + 5:
            continue
        out.append((px0, py0, px1, py1))
    return out


def _bg_text(art: Art) -> str:
    return (f"Solid {art.background['colour']} background found and left out of the checks and the size "
            f"(about {art.background['pct']:.0f}% of the canvas).")


def _fmt_in(v):
    return f'{v:.2f}"'


# ------------------------------------------------------------ main entry
def run_preflight(data: bytes, file_name: str, method: str, size_preset: str,
                  rules: dict | None = None, use_vision: bool = True, job_id: str | None = None,
                  target_width_in: float | None = None, target_height_in: float | None = None) -> dict:
    """target_width_in / target_height_in: the final size the Account Executive entered (optional).
    Without one, art is checked at its own size and only ever reduced to fit the size option."""
    rules = rules or load_rules()
    for v in (target_width_in, target_height_in):
        if v is not None and v <= 0:
            raise ValueError("Final size must be greater than zero.")
    job_id = job_id or str(uuid.uuid4())
    size = rules["sizes"].get(size_preset)
    mrules = rules["methods"].get(method)
    base = {"job_id": job_id, "rules_version": rules["version"], "method": method, "size_preset": size_preset,
            "file": {"name": file_name}, "checks": [], "fixes": [], "images": {}, "skipped": []}
    if mrules is None or size is None or method not in size["methods"]:
        raise ValueError(f"Size '{size_preset}' isn't available for method '{method}'.")

    try:
        art = open_art(file_name, data, size, {"w": target_width_in, "h": target_height_in})
    except CannotCheck as e:
        msg = str(e)
        if msg == "ai_pdf_compat":
            r = next(x for x in rules["accepted_files"]["rules"] if x["id"] == "ai_pdf_compat")
            msg = r["message"]
            base["checks"].append({"id": "ai_pdf_compat", "label": LABELS["ai_pdf_compat"],
                                   "status": "cannot_check", "detail": msg})
        base.update(verdict="cannot_check", summary=msg)
        return base

    art.size_preset = size_preset
    art.file_name = file_name
    base["file"].update(type=art.file_type, kind=art.kind)
    if art.kind == "raster":
        base["file"]["px"] = [int(art.rgba.shape[1]), int(art.rgba.shape[0])]
    base["final_size_in"] = {"w": round(art.final_in[0], 2), "h": round(art.final_in[1], 2)}
    size_txt = f'{_fmt_in(art.final_in[0])} x {_fmt_in(art.final_in[1])}'
    base["sizing"] = {"basis": art.size_basis, "note": {
        "entered": f"Checked at the size entered: {size_txt}.",
        "reduced": f"Art is larger than the size option, so it was reduced to {size_txt}.",
        "artwork": (f"No final size entered, so it was checked at its own size: {size_txt}. "
                    "Art is never enlarged unless you enter a size." if art.kind == "vector" else
                    f"No final size entered, so it was checked at the largest size it prints well (300 DPI): "
                    f"{size_txt}. Enter a size to check it bigger."),
    }[art.size_basis]}

    preview = imaging.preview_image(art.rgba)
    checks = Checks(mrules, rules.get("customer_common"))

    # ---- common
    if art.pages > 1:
        checks.add("multi_artboard", "attention",
                   f"File has {art.pages} artboards or pages. Only the first was checked.")
    crop_rule = rules["scaling"]["art_vs_artboard"]
    if art.loose_crop:
        checks.add("loose_crop", crop_rule["on_fail"], crop_rule["message"], customer=crop_rule.get("customer"))
    else:
        checks.add("loose_crop", "pass", "Artwork fills its artboard.")

    if art.background and art.background.get("checker"):
        checks.add("fake_transparency", "fail",
                   "The background is a picture of the transparency checkerboard, not real transparency. "
                   "Ask the customer for a truly transparent PNG or a vector file.")
    elif art.background and method != "dtf":
        checks.fail_or("has_background", True, _bg_text(art))
    {"screenprint": _screenprint, "dtf": _dtf, "embroidery": _embroidery}[method](art, checks, preview)

    # ---- visual review (judgement + summary). Claude runs it here when configured;
    # otherwise the caller (Lovable) runs it and posts the answer to /preflight/apply-review.
    review = None
    claude_on = use_vision and vision.enabled()
    if claude_on:
        review = vision.review(imaging.on_grey(art.rgba), mrules["label"], art.final_in, checks.items)
    if method == "embroidery":
        _embroidery_vision(checks, review, art.final_in[1], art.live_text_cap_in, art.long_narrow)

    for name, img in checks.overlays.items():
        base["images"][name] = imaging.png_data_uri(img)
    base["images"]["preview"] = imaging.png_data_uri(preview)
    if checks.overlays:
        base["images"]["marked"] = imaging.png_data_uri(imaging.marked(
            preview, [(checks.overlay_status[n], o) for n, o in checks.overlays.items()]))
    base["notes"] = (art.scan.notes[:5] if art.scan else []) + art.notes
    base["review_context"] = {"method_label": mrules["label"], "final_size_in": list(art.final_in),
                              "live_text_cap_in": art.live_text_cap_in, "long_narrow": art.long_narrow}
    if review is not None:
        base["review"] = {"done": True, "by": "claude"}
    else:
        base["review"] = {"done": False, "by": None,
                          "request": vision.request(mrules["label"], art.final_in, checks.items)}
        base["images"]["review"] = "data:image/png;base64," + base64.b64encode(imaging.on_grey(art.rgba)).decode()
    _finalize(base, checks.items, rules, review)
    return base


def _finalize(base: dict, items: list[dict], rules: dict, review: dict | None):
    """Verdict, ordering, fixes and summary from the check items."""
    base["checks"] = sorted(items, key=lambda c: -STATUS_RANK[c["status"]])
    base["skipped"] = [c["label"] for c in items if c["status"] == "not_checked"]
    worst = max((c["status"] for c in items), key=lambda s: STATUS_RANK[s], default="pass")
    base["verdict"] = "pass" if worst == "not_checked" else worst
    base["fixes"] = []
    seen = set()
    for c in base["checks"]:
        fid = c.get("fix")
        if fid and fid not in seen and c["status"] in ("fail", "attention"):
            seen.add(fid)
            f = rules["fixes"].get(fid, {})
            base["fixes"].append({"fix_id": fid, "label": f.get("label", fid), "tool": f.get("tool"),
                                  "manual": bool(f.get("manual")), "pre_step": f.get("pre_step"),
                                  "output": f.get("output"), "sop": f.get("sop"), "for_checks": [c["id"]]})
        elif fid and fid in seen and c["status"] in ("fail", "attention"):
            next(x for x in base["fixes"] if x["fix_id"] == fid)["for_checks"].append(c["id"])
    base["summary"] = (review or {}).get("summary") or _fallback_summary(base)


def apply_review(result: dict, review: dict, rules: dict | None = None, reviewer: str = "external") -> dict:
    """Merge a visual review done elsewhere (Lovable AI) into an earlier /preflight result.
    Thresholds still come from the rules file. Safe to call again with a newer review."""
    rules = rules or load_rules()
    if result.get("verdict") == "cannot_check":
        return result
    mrules = rules["methods"].get(result.get("method"))
    ctx = result.get("review_context")
    if mrules is None or not ctx:
        raise ValueError("That doesn't look like a preflight result from this service.")
    review = vision.validate(review)
    checks = Checks(mrules, rules.get("customer_common"))
    checks.items = [c for c in result.get("checks", []) if not c.get("from_review")]
    if result["method"] == "embroidery":
        _embroidery_vision(checks, review, ctx["final_size_in"][1], ctx.get("live_text_cap_in"),
                           ctx.get("long_narrow"))
    out = dict(result)
    out["images"] = {k: v for k, v in (result.get("images") or {}).items() if k != "review"}
    out["review"] = {"done": True, "by": reviewer}
    _finalize(out, checks.items, rules, review)
    return out


def _fallback_summary(result: dict) -> str:
    bad = [c for c in result["checks"] if c["status"] in ("fail", "attention")]
    size = result.get("final_size_in", {})
    if not bad:
        return f'Looks ready to print at {size.get("w")}" x {size.get("h")}".'
    lead = "Needs fixing before production" if result["verdict"] == "fail" else "Worth a look before production"
    names = ", ".join(c["label"][0].lower() + c["label"][1:] for c in bad[:3])
    return f"{lead}: {names}."


# ---------------------------------------------------------- screen print
def _vector_structure(art: Art, checks: Checks, preview, cid: str):
    """Clipping masks / pattern fills, from SVG XML or the PDF scan."""
    s = art.scan
    if cid == "clipping_masks":
        n = art.svg["clips"] if art.svg else len(s.clips)
        boxes = [] if art.svg else s.clips
        ov = imaging.box_overlay(_pt_boxes_to_px(art, boxes, preview.size), preview.size) if boxes else None
        checks.fail_or(cid, n > 0, f"Found {n}.", "None found.", overlay=ov)
    elif cid == "pattern_fills":
        n = art.svg["pattern_fills"] if art.svg else len(s.pattern_fills)
        boxes = [] if art.svg else s.pattern_fills
        ov = imaging.box_overlay(_pt_boxes_to_px(art, boxes, preview.size), preview.size) if boxes else None
        checks.fail_or(cid, n > 0, f"Found {n}.", "None found.", overlay=ov)


def _transparency(art: Art):
    if art.svg is not None:
        return list(dict.fromkeys(art.svg["transparency"]))
    return list(dict.fromkeys(r for r, _ in art.scan.transparency))


def _gradient_count(art: Art) -> int:
    if art.svg is not None:
        return art.svg["gradients"]
    return len(art.scan.gradients)


def _ink_rgbs(art: Art, drop_keys=()) -> list | None:
    """The file's inks as 0-255 RGB, or None when they can't be told apart reliably
    (spot colours without a preview colour, gradients, placed images, or lots of colours)."""
    keys = _vector_colours(art, drop_keys)
    rgbs = [art.scan.colours.get(k) for k in keys]
    if not rgbs or len(rgbs) > 8 or _gradient_count(art) or art.scan.images:
        return None
    if any(c is None for c in rgbs):
        # Spot colours carry no screen colour in the scan: read the inks from the render instead.
        n, kept = imaging.count_colours(art.rgba)
        return [c for c, _ in kept] if 1 <= n <= 8 else None
    return [tuple(int(round(v * 255)) for v in c) for c in rgbs]


def k_same(stroke, fill_at, bk) -> bool:
    w, b, f, k = stroke
    return k is not None and k in fill_at.get(bk(b), ())


def _pct(p: float) -> str:
    return f"{p:.1f}%" if p >= 0.1 else "under 0.1%"


def _vector_colours(art: Art, drop_keys=()) -> list[str]:
    cols = {k: v for k, v in art.scan.colours.items() if k not in drop_keys}
    if art.background:
        bg = np.array(art.background["rgb"], float)
        # Colours that are a near match for the background (e.g. #231F20 "black" on a #000000
        # background) are the garment colour too, not an extra ink.
        bg_lab = imaging.rgb2lab((bg / 255).reshape(1, 1, 3))[0, 0]
        cols = {k: v for k, v in cols.items()
                if v is None or np.linalg.norm(imaging.rgb2lab(np.clip(np.array(v, float), 0, 1).reshape(1, 1, 3))[0, 0] - bg_lab) > 15}
    return imaging.merge_vector_colours(cols)


def _screenprint(art: Art, checks: Checks, preview):
    r = checks.rule
    if art.kind == "raster":
        checks.add("is_vector", "fail", r("is_vector")["message"] + " This is a raster image.")
        vs = r("vectorize_source")
        if art.dpi < vs["min_dpi"] - 0.5:
            checks.add("vectorize_source", "attention",
                       vs["message"].format(dpi=f"{art.dpi:.0f}", width=_fmt_in(art.final_in[0])))
        else:
            checks.add("vectorize_source", "pass", f"{art.source_dpi or art.dpi:.0f} DPI at print size, enough to vectorize.")
        n, _ = imaging.count_colours(art.rgba)
        mx = r("max_colours")["max"]
        checks.fail_or("max_colours", n > mx, f"About {n} colours found (limit {mx}, highlight white counts).",
                       f"About {n} colour{'s' if n != 1 else ''} found.")
        for cid in ("min_line_weight", "no_transparency", "clipping_masks", "pattern_fills", "embedded_raster",
                    "gradients", "live_text"):
            checks.add(cid, "not_checked", "Checked after the art is vectorized.")
        return

    checks.add("is_vector", "pass", "Vector file.")
    # line weight: exact strokes, plus thin filled shapes from the render
    lw = r("min_line_weight")
    thr_pt = lw["threshold_pt"]
    to = r("trace_outlines")
    info = art.scan.stroke_info if len(art.scan.stroke_info) == len(art.scan.strokes) else [(False, None)] * len(art.scan.strokes)
    # A stroke "outlines a shape" when it's on a filled path, or its box matches a filled path's box
    # (Image Trace / Illustrator writes the outline as a separate path).
    tol = 0.5
    def _bk(b):
        return tuple(round(v / tol) for v in b)
    fill_at = {}
    for b, k in art.scan.fill_boxes:
        fill_at.setdefault(_bk(b), set()).add(k)
    def _on_fill(b, f):
        return f or _bk(b) in fill_at
    raw = [(w * art.scale, b, f, k) for (w, b), (f, k) in zip(art.scan.strokes, info)]
    # A stroke in the same colour as the shape it outlines is part of that shape, not a line
    # (Matt, 2026-12-11). It only makes the shape a little bolder.
    strokes = [(w, b, _on_fill(b, f), k) for w, b, f, k in raw if not k_same((w, b, f, k), fill_at, _bk)]
    # Compound shapes split into several outline paths, so not every one matches a box. If most
    # hairlines in a colour outline shapes, treat that colour's hairlines as outlines.
    by_key = {}
    for w, b, f, k in strokes:
        if w < to["max_pt"]:
            by_key.setdefault(k, []).append(f)
    outline_colours = {k for k, fs in by_key.items() if sum(fs) >= 0.5 * len(fs)}
    strokes = [(w, b, f or (w < to["max_pt"] and k in outline_colours), k) for w, b, f, k in strokes]
    # Hairline outlines on filled shapes are tracing leftovers, not printable lines (Matt, 2026-12-11).
    outlines = [s for s in strokes if s[2] and s[0] < to["max_pt"]]
    outline_keys = {s[3] for s in outlines}
    thin_strokes = [(w, b) for w, b, f, k in strokes if w < thr_pt and not (f and w < to["max_pt"])]
    # colours used only by those outlines aren't inks
    real_stroke_keys = {k for w, b, f, k in strokes if not (f and w < to["max_pt"])}
    drop_keys = {k for k in outline_keys if art.scan.colour_uses.get(k) == {"stroke"} and k not in real_stroke_keys}
    # Measure each ink on its own (Matt, 2026-12-11): white lines inside a solid black shape have
    # no outside edge, so measuring the whole design's outline misses them.
    inks = _ink_rgbs(art, drop_keys)
    stats, mask, min_w_in = {}, None, None
    art_px = max(1, int((art.rgba[..., 3] > 127).sum()))
    dots, dot_masks = [], []
    for hexc, ink_alpha in imaging.split_inks(art.rgba, inks):
        dots += imaging.tiny_dots(ink_alpha, art.dpi, r("halftone_dots")["max_median_pt"] / 72, mask_out=dot_masks)
        st = {}
        m, mw = imaging.thin_features(ink_alpha, art.dpi, thr_pt / 72, stats=st)
        if m is None:
            continue
        # report as a share of the whole design, so a tiny ink can't swing the result
        share = int((ink_alpha > 127).sum()) / art_px
        # worst single screen: standalone thin share of that ink, with its share of the design
        if st.get("isolated_pct", 0) * share >= lw.get("specks_max_pct", 0):
            stats["screen_isolated_pct"] = max(stats.get("screen_isolated_pct", 0.0), st["isolated_pct"])
        for key in ("thin_pct", "isolated_pct", "attached_pct"):
            if key in st:
                st[key] *= share
        mask = m if mask is None else (mask | m)
        min_w_in = mw if min_w_in is None else min(min_w_in, mw)
        for key in ("isolated_pct", "attached_pct"):
            stats[key] = stats.get(key, 0.0) + st.get(key, 0.0)
        if st.get("isolated_min_in") and (not stats.get("isolated_min_in") or st["isolated_min_in"] < stats["isolated_min_in"]):
            stats["isolated_min_in"] = st["isolated_min_in"]
    min_found = min([w for w, _ in thin_strokes] + ([min_w_in * 72] if min_w_in else []), default=None)
    ov = imaging.mask_overlay(mask, preview.size) if mask is not None else None
    if thin_strokes:
        box_ov = imaging.box_overlay(_pt_boxes_to_px(art, [b for _, b in thin_strokes], preview.size), preview.size)
        ov = box_ov if ov is None else Image.alpha_composite(ov, box_ov)
    iso_pct = stats.get("isolated_pct", 0.0)
    att_pct = stats.get("attached_pct", 0.0)
    if min_found is None:
        checks.add("min_line_weight", "pass", f"Nothing under {thr_pt:g} pt at print size.")
    elif (stats.get("screen_isolated_pct", 0) >= lw.get("isolated_fail_pct", 1.0) and not thin_strokes
          and max(art.final_in) >= lw.get("large_print_in", 1e9)):
        # Big prints: lost detail in a busy design is unlikely to be noticed (Matt, 2026-12-11).
        checks.add("min_line_weight", "attention",
                   lw["message_isolated_large"].format(pct=_pct(stats["screen_isolated_pct"]))
                   + f" Thinnest: {min_found:.2f} pt.", overlay=ov, customer=lw.get("customer_isolated_large"))
    elif thin_strokes or stats.get("screen_isolated_pct", 0) >= lw.get("isolated_fail_pct", 1.0):
        # Stroked lines, or thin pieces standing on their own, won't hold on the screen.
        thinnest = min([w for w, _ in thin_strokes] + ([stats["isolated_min_in"] * 72] if stats.get("isolated_min_in") else []),
                       default=min_found)
        checks.add("min_line_weight", "fail", lw["message"] + f" Thinnest found: {thinnest:.2f} pt at print size.", overlay=ov)
    elif iso_pct >= lw.get("specks_max_pct", 0):
        msg = lw["message_isolated"].format(pct=_pct(iso_pct))
        if att_pct >= lw.get("specks_max_pct", 0):
            msg += " " + lw["message_attached"].format(pct=_pct(att_pct))
        checks.add("min_line_weight", "attention", msg + f" Thinnest: {min_found:.2f} pt.", overlay=ov,
                   customer=lw.get("customer_isolated"))
    elif att_pct >= lw.get("specks_max_pct", 0):
        checks.add("min_line_weight", "attention", lw["message_attached"].format(pct=_pct(att_pct))
                   + f" Thinnest: {min_found:.2f} pt.", overlay=ov, customer=lw.get("customer_attached"))
    else:
        checks.add("min_line_weight", "pass", lw["message_specks"].format(pct=_pct(iso_pct + att_pct))
                   + f" Thinnest: {min_found:.2f} pt.", overlay=ov)
    hd = r("halftone_dots")
    if len(dots) >= hd["min_dots"] and np.median(dots) * 72 < hd["max_median_pt"]:
        dm = None
        for m in dot_masks:
            m = imaging.shrink_mask(m, preview.size)
            dm = m if dm is None else (dm | m)
        checks.add("halftone_dots", "attention", hd["message"].format(n=f"{len(dots):,}", median=f"{np.median(dots) * 72:.2f} pt"),
                   overlay=imaging.mask_overlay(dm, preview.size) if dm is not None else None)
    else:
        checks.add("halftone_dots", "pass", "No texture of tiny dots.")
    if outlines:
        k = next(iter(outline_keys))
        rgb = art.scan.colours.get(k)
        colour = "#%02X%02X%02X" % tuple(int(round(c * 255)) for c in rgb) if rgb else (k or "unknown colour")
        checks.add("trace_outlines", "attention", to["message"].format(n=len(outlines), colour=colour),
                   overlay=imaging.box_overlay(_pt_boxes_to_px(art, [s[1] for s in outlines], preview.size), preview.size))
    else:
        checks.add("trace_outlines", "pass", "None found.")

    tr = _transparency(art)
    checks.fail_or("no_transparency", bool(tr), "Found: " + ", ".join(tr[:4]) + "." if tr else "", "None found.")
    _vector_structure(art, checks, preview, "clipping_masks")
    _vector_structure(art, checks, preview, "pattern_fills")
    n_img = art.svg["images"] if art.svg else len(art.scan.images)
    checks.fail_or("embedded_raster", n_img > 0, f"Found {n_img}.", "None found.")

    cols = _vector_colours(art, drop_keys)
    mx = r("max_colours")["max"]
    checks.fail_or("max_colours", len(cols) > mx, f"{len(cols)} colours found (limit {mx}, highlight white counts).",
                   f"{len(cols)} colour{'s' if len(cols) != 1 else ''} found.")
    ng = _gradient_count(art)
    checks.fail_or("gradients", ng > 0, f"Found {ng}.", "None found.")
    n_text = art.svg["text"] if art.svg else len(art.scan.text_sizes)
    checks.fail_or("live_text", n_text > 0, "", "All text is outlined.")


# ------------------------------------------------------------------- DTF
def _dtf(art: Art, checks: Checks, preview):
    r = checks.rule
    checks.add("vector_preferred", "pass", "Vector file." if art.kind == "vector" else
               "Raster file. That's fine for DTF; vector gives the cleanest edges.")
    min_dpi = r("min_resolution")["min_dpi"]
    if art.kind == "raster":
        dpi = art.source_dpi or art.dpi
        checks.fail_or("min_resolution", dpi < min_dpi - 0.5,
                       f"{dpi:.0f} DPI at {_fmt_in(art.final_in[0])} wide. Good to about "
                       f"{_fmt_in(art.final_in[0] * dpi / min_dpi)} wide.",
                       f"{dpi:.0f} DPI at {_fmt_in(art.final_in[0])} wide." if art.size_basis != "artwork" else
                       f"Prints well up to {_fmt_in(art.final_in[0])} wide. Enter a final size to check larger.")
        if art.background and not art.background.get("checker"):
            checks.fail_or("has_background", True, _bg_text(art))
        elif not art.background:
            bg = imaging.background_check(art.rgba)
            if bg["kind"] == "full rectangle (photo or texture)":
                # A full photo prints as a rectangle, and that's acceptable (Matt, 2026-12-10).
                checks.add("has_background", "pass", "Full photo: it prints as a rectangle, edge to edge.")
            else:
                checks.fail_or("has_background", bg["has_background"], f"Detected: {bg['kind']}.", "Transparent background.")
    else:
        imgs = [i for i in art.scan.images if i["px_w"] and i["placed_w_pt"]]
        if imgs:
            dpis = [i["px_w"] / (i["placed_w_pt"] * art.scale / 72) for i in imgs]
            low = min(dpis)
            checks.fail_or("min_resolution", low < min_dpi - 0.5,
                           f"A placed image is {low:.0f} DPI at print size.",
                           f"Placed images are at least {low:.0f} DPI at print size.")
        else:
            checks.add("min_resolution", "pass", "Vector, so resolution isn't a concern.")
        if art.background:
            checks.fail_or("has_background", True, _bg_text(art))
        else:
            checks.add("has_background", "pass", "No background shape found.")

    edge = r("edge_semi_transparency")
    large = r("large_semi_transparent_area")
    sc = art.scan
    raster_in_vector = bool(sc and (getattr(sc, "images", None) or getattr(sc, "transparency", None)
                                    or getattr(sc, "gradients", None)))
    if art.kind == "vector" and not raster_in_vector:
        # Pure vector edges are hard; any softness is our own rendering (Matt, 2026-12-10).
        checks.add("large_semi_transparent_area", "pass", "Vector art with no images, transparency or gradients.")
        checks.add("edge_semi_transparency", "pass", "Vector edges are hard.")
        _dtf_rest(art, checks, preview)
        return

    alpha = art.alpha_hard if art.alpha_hard is not None else art.rgba[..., 3]
    soft, pct = imaging.soft_beyond_edges(alpha, edge["max_edge_width_px_at_300dpi"], tuple(large["alpha_band"]))
    ov = imaging.mask_overlay(soft, preview.size) if soft is not None else None
    if pct > large["max_area_pct_of_art"]:
        checks.add("large_semi_transparent_area", large["on_fail"],
                   f"{large['message']} About {pct:.0f}% of the art.", overlay=ov)
        checks.add("edge_semi_transparency", "pass", "Covered by the semi-transparent areas check.")
    else:
        checks.add("large_semi_transparent_area", "pass", "None found.")
        has_soft_edges = soft is not None and pct > 0.05
        checks.fail_or("edge_semi_transparency", has_soft_edges, f"About {pct:.1f}% of the art.",
                       "Edges are clean.", overlay=ov if has_soft_edges else None)

    _dtf_rest(art, checks, preview)


def _dtf_rest(art: Art, checks: Checks, preview):
    r = checks.rule
    g = r("out_of_gamut")
    oog, opct, profile = imaging.out_of_gamut(art.rgba, g["delta_e_max"])
    if profile is None:
        checks.add("out_of_gamut", "not_checked", "No CMYK profile installed on the server.")
    else:
        flagged = opct >= g["min_area_pct"]
        checks.fail_or("out_of_gamut", flagged, f"About {opct:.0f}% of the art.", "All colours print in CMYK.",
                       overlay=imaging.mask_overlay(oog, preview.size) if (flagged and oog is not None) else None)

    _dtf_thin_lines(art, checks, preview)
    if art.kind == "vector":
        _vector_structure(art, checks, preview, "clipping_masks")
        _vector_structure(art, checks, preview, "pattern_fills")
    ow = r("off_white")
    if ow:
        a = art.rgba
        opaque = a[..., 3] > 250
        mn = a[..., :3].min(axis=2)
        light = opaque & (mn >= ow["near_white_min"])
        pure = light & (mn >= 253)
        if opaque.any() and light.sum() / opaque.sum() >= ow["min_area_pct"] / 100 and pure.sum() < 0.5 * light.sum():
            c = np.median(a[light & ~pure][:, :3], axis=0).astype(int)
            checks.add("off_white", ow["on_fail"], ow["message"].format(hex="#%02X%02X%02X" % tuple(c)))
        else:
            checks.add("off_white", "pass", "No off-white areas.")
    nm = r("name_colour")
    if nm:
        words = set(re.findall(r"[a-z]+", Path(getattr(art, "file_name", "") or "").stem.lower()))
        if "white" in words and not imaging.all_white(art.rgba):
            checks.add("name_colour", nm["on_fail"], nm["message_white"], customer=nm.get("customer_white"))


def _dtf_thin_lines(art: Art, checks: Checks, preview):
    """White holds fine lines on DTF; coloured lines need to be thicker or they may not stick."""
    fd = checks.rule("fine_detail")
    w_pt, c_pt = fd.get("min_feature_pt_white_only"), fd.get("min_feature_pt_colour")
    if w_pt is None or c_pt is None:
        checks.add("fine_detail", "not_checked", "Thresholds not set yet.")
        return
    mask, found, dots = imaging.isolated_thin(art.rgba, art.dpi, w_pt / 72, c_pt / 72,
                                              hold_span_in=fd.get("hold_span_in", 0.5))
    hd = checks.rule("halftone_dots")
    if hd:
        med = float(np.median(dots)) * 72 if dots else None
        if len(dots) >= hd["min_dots"] and med < hd["max_median_pt"]:
            specks = len(dots) < hd.get("halftone_min_dots", 500)
            msg = hd["message_specks"] if specks else hd["message"]
            checks.add("halftone_dots", hd["on_fail"], f"{msg} {len(dots)} found, typically {med:.1f} pt.",
                       customer=hd.get("customer_specks") if specks else None)
        else:
            checks.add("halftone_dots", "pass", "No tiny halftone dots." if not dots else
                       f"Dots are typically {med:.1f} pt, big enough to hold.")
    if not found:
        checks.add("fine_detail", "pass", f"No separate white pieces under {w_pt:g} pt or coloured pieces under {c_pt:g} pt.")
        return
    msgs, notes = [], []
    for is_white, thr, msg, note in ((False, c_pt, fd["message_colour"], fd.get("customer_colour")),
                                     (True, w_pt, fd["message_white"], fd.get("customer_white"))):
        ws = [w for wh, w in found if wh == is_white]
        if ws:
            msgs.append(f"{msg} Thinnest found: {min(ws) * 72:.1f} pt (limit {thr:g} pt).")
            notes.append(note or "")
    checks.add("fine_detail", fd["on_fail"], " ".join(msgs), overlay=imaging.mask_overlay(mask, preview.size),
               customer=" ".join(n for n in notes if n) or None)


# ------------------------------------------------------------ embroidery
def _embroidery(art: Art, checks: Checks, preview):
    r = checks.rule
    if art.kind == "vector":
        ng = _gradient_count(art)
        if ng:
            checks.add("gradients", "fail", f"{r('gradients')['message']} Found {ng}.")
        _vector_structure(art, checks, preview, "clipping_masks")
        _vector_structure(art, checks, preview, "pattern_fills")
        cols = _vector_colours(art)
        n = len(cols)
        if art.scan.images:          # placed image (often a PNG wrapped in an SVG): count its pixels too
            n = max(n, imaging.count_colours(art.rgba)[0])
    else:
        n, _ = imaging.count_colours(art.rgba)
    mx = r("max_colours")["max"]
    checks.fail_or("max_colours", n > mx, f"About {n} colours found (limit 6 plus black and white).",
                   f"About {n} colour{'s' if n != 1 else ''} found.")

    res = r("min_resolution")
    if res and art.kind == "raster":
        src = art.source_dpi or art.dpi
        low = src < res["attention_below_dpi"]
        checks.fail_or("min_resolution", low, f"About {src:.0f} DPI at this size.",
                       f"About {src:.0f} DPI at this size.")
    bgm = r("mixed_background")
    if bgm and art.mixed_background:
        checks.add("mixed_background", bgm["on_fail"], bgm["message"])

    ar = r("aspect_ratio")
    if ar and art.size_preset not in ar.get("skip_sizes", []):
        long_in, short_in = max(art.final_in), min(art.final_in)
        if short_in > 0 and long_in / short_in >= ar["min_ratio"] and short_in < ar["max_short_side_in"]:
            # raised only when something in it is too small (see _embroidery_vision)
            art.long_narrow = (f"At this size it's only {_fmt_in(short_in)} "
                               f"{'tall' if art.final_in[0] >= art.final_in[1] else 'wide'}.")

    sh = r("shading")
    if sh and (art.kind == "raster" or (art.scan and art.scan.images)):
        n_sh = imaging.shade_count(art.rgba)
        checks.fail_or("shading", n_sh > sh["max_shades"], f"About {n_sh} shades found.",
                       "Flat colour, suitable for thread.")

    tx = r("texture")
    if tx and (art.kind == "raster" or (art.scan and art.scan.images)):
        share, _ = imaging.off_palette(art.rgba, art.dpi)
        flagged = share * 100 > tx["max_off_palette_pct"]
        checks.fail_or("texture", flagged, f"About {share * 100:.0f}% of the art doesn't match its main colours.",
                       "Clean, flat areas of colour.")  # no highlight: it would cover most of the art

    lw = r("min_line_width")
    mask, min_w_in = imaging.thin_features(art.rgba[..., 3], art.dpi, lw["attention_below_mm"] / 25.4)
    ov = imaging.mask_overlay(mask, preview.size) if mask is not None else None
    if min_w_in is None:
        checks.add("min_line_width", "pass", f"Nothing under {lw['attention_below_mm']:g} mm at print size.")
    else:
        mm = min_w_in * 25.4
        status = "fail" if lw.get("fail_below_mm") and mm < lw["fail_below_mm"] else "attention"
        checks.add("min_line_width", status, f"{lw['message']} Thinnest found: {mm:.1f} mm.", overlay=ov)

    if art.kind == "vector" and art.scan.text_sizes:
        art.live_text_cap_in = min(art.scan.text_sizes) * art.scale * 0.7 / 72  # cap height ~70% of font size


def _embroidery_vision(checks: Checks, review: dict | None, final_h_in: float, live_cap_in: float | None,
                       long_narrow: str | None = None):
    """Checks that need the visual review. Items added here are marked from_review so a later
    review can replace them."""
    start = len(checks.items)
    r = checks.rule
    have_gradient = any(c["id"] == "gradients" for c in checks.items)
    if review is None:
        if not have_gradient:
            checks.add("gradients", "not_checked", "Visual review unavailable.")
        checks.add("photo_detail", "not_checked", "Visual review unavailable.")
    else:
        if not have_gradient:
            checks.fail_or("gradients", review["has_gradients"], "Found in the visual review.", "None found.")
        checks.fail_or("photo_detail", review["photo_realistic"], "", "Flat artwork, suitable for thread.")
    for cid, key in (("hatching", "has_hatching"), ("photo_of_object", "photo_of_object"),
                     ("contact_details", "has_contact_details"), ("photo_of_people", "photo_of_people"),
                     ("distressed", "has_distressed_texture")):
        if r(cid):
            if review is None or review.get(key) is None:
                checks.add(cid, "not_checked", "Visual review unavailable.")
            else:
                checks.fail_or(cid, review[key], "Found in the visual review.", "None found.")

    # text height: live text (vector) and/or visual estimate
    thr = r("min_text_height")["threshold_in"]
    heights = [live_cap_in] if live_cap_in else []
    if review and review.get("smallest_text_height_fraction"):
        heights.append(review["smallest_text_height_fraction"] * final_h_in)
    if heights:
        h = min(heights)
        checks.fail_or("min_text_height", h < thr, f"Smallest text is about {_fmt_in(h)} tall.",
                       f"Smallest text is about {_fmt_in(h)} tall.")
    elif review is not None:
        checks.add("min_text_height", "pass", "No text found.")
    else:
        checks.add("min_text_height", "not_checked", "Visual review unavailable.")

    concerns = (review or {}).get("fine_detail_concerns") or []
    if concerns:
        checks.add("fine_detail", "attention", r("fine_detail")["message"] + " " + "; ".join(concerns[:4]) + ".")
    elif review is not None:
        checks.add("fine_detail", "pass", "No fine detail concerns from the visual review.")
    else:
        checks.add("fine_detail", "not_checked", "Visual review unavailable.")
    ar = r("aspect_ratio")
    too_small = any(c["id"] in ("min_text_height", "fine_detail") and c["status"] in ("fail", "attention")
                    for c in checks.items[start:])
    if ar and long_narrow and too_small:
        checks.add("aspect_ratio", ar["on_fail"], f"{ar['message']} {long_narrow}")
    for item in checks.items[start:]:
        item["from_review"] = True
