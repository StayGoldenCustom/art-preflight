"""Pixel-level checks that work the same for raster files and rendered vectors."""
from __future__ import annotations

import base64
import functools
import io
import os
import shutil

import numpy as np
from PIL import Image, ImageCms, ImageDraw
from scipy import ndimage as ndi
from .colour import deltaE_ciede2000, rgb2lab

Image.MAX_IMAGE_PIXELS = 200_000_000
HIGHLIGHT = (255, 0, 200, 190)          # drawing colour; recoloured by status in tint()
STATUS_COLOURS = {"fail": (255, 40, 150, 210),       # pink
                  "attention": (255, 170, 0, 210)}   # amber


# ---------------------------------------------------------------- geometry
def fit_to_box(w: float, h: float, max_w: float, max_h: float | None) -> float:
    """Scale factor that fits w x h inside the size box, keeping proportions."""
    s = max_w / w
    if max_h:
        s = min(s, max_h / h)
    return s


def alpha_bbox(alpha: np.ndarray, thresh: int = 8):
    ys, xs = np.nonzero(alpha > thresh)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def resample_alpha(alpha: np.ndarray, factor: float) -> np.ndarray:
    if abs(factor - 1) < 1e-3:
        return alpha
    h, w = alpha.shape
    nw, nh = max(1, round(w * factor)), max(1, round(h * factor))
    return np.asarray(Image.fromarray(alpha).resize((nw, nh), Image.BILINEAR))


def resample_rgba(rgba: np.ndarray, max_side: int) -> np.ndarray:
    h, w = rgba.shape[:2]
    if max(h, w) <= max_side:
        return rgba
    f = max_side / max(h, w)
    return np.asarray(Image.fromarray(rgba, "RGBA").resize((round(w * f), round(h * f)), Image.LANCZOS))


# ------------------------------------------------------------- background
def background_check(rgba: np.ndarray) -> dict:
    """Detect a background: no transparency at all, or an opaque frame around the art."""
    alpha = rgba[..., 3]
    if alpha.min() >= 250:
        border = np.concatenate([rgba[0, :, :3], rgba[-1, :, :3], rgba[:, 0, :3], rgba[:, -1, :3]]).astype(float)
        uniform = np.mean(np.linalg.norm(border - np.median(border, axis=0), axis=1) < 20) > 0.9
        return {"has_background": True, "kind": "solid colour" if uniform else "full rectangle (photo or texture)"}
    frame = np.concatenate([alpha[0, :], alpha[-1, :], alpha[:, 0], alpha[:, -1]])
    if np.mean(frame > 200) > 0.5:
        return {"has_background": True, "kind": "opaque frame around the artwork"}
    return {"has_background": False, "kind": None}


def find_solid_background(rgba: np.ndarray):
    """A solid colour filling the whole canvas edge (a background rectangle, a white JPG
    background, or a garment-colour stand-in like magenta). Returns the RGB colour or None."""
    alpha = rgba[..., 3]
    frame_a = np.concatenate([alpha[0, :], alpha[-1, :], alpha[:, 0], alpha[:, -1]])
    if np.mean(frame_a > 250) < 0.95:
        return None
    border = np.concatenate([rgba[0, :, :3], rgba[-1, :, :3], rgba[:, 0, :3], rgba[:, -1, :3]]).astype(float)
    colour = np.median(border, axis=0)
    if np.mean(np.linalg.norm(border - colour, axis=1) < 20) < 0.9:
        return None
    return tuple(int(c) for c in colour)


def mixed_background(rgba: np.ndarray) -> bool:
    """An opaque canvas edge that isn't one solid colour: a gradient, photo, pattern or
    screenshot clutter around the art. Call only after solid and checkerboard checks fail."""
    alpha = rgba[..., 3]
    frame_a = np.concatenate([alpha[0, :], alpha[-1, :], alpha[:, 0], alpha[:, -1]])
    if np.mean(frame_a > 250) < 0.95:
        return False
    border = np.concatenate([rgba[0, :, :3], rgba[-1, :, :3], rgba[:, 0, :3], rgba[:, -1, :3]]).astype(float)
    return bool(np.mean(np.linalg.norm(border - np.median(border, axis=0), axis=1) < 20) < 0.9)


def find_checkerboard(rgba: np.ndarray):
    """A picture of the transparency checkerboard (two light greys alternating around the
    edge), common in 'transparent' PNGs from AI image tools. Returns the two colours or None."""
    if rgba[..., 3].min() < 250:
        return None
    border = np.concatenate([rgba[0, :, :3], rgba[-1, :, :3], rgba[:, 0, :3], rgba[:, -1, :3]]).astype(int)
    q = (border // 6) * 6
    keys, counts = np.unique(q[:, 0] * 65536 + q[:, 1] * 256 + q[:, 2], return_counts=True)
    order = np.argsort(counts)[::-1]
    if len(order) < 2:
        return None
    share = counts[order[:2]] / len(border)
    cols = [np.array([(k >> 16) & 255, (k >> 8) & 255, k & 255]) + 3 for k in keys[order[:2]]]
    near = [np.abs(border - c).sum(axis=1) <= 18 for c in cols]
    both = np.mean(near[0] | near[1])
    greyish = all(c.max() - c.min() < 20 and c.mean() > 120 for c in cols)
    distinct = np.abs(cols[0] - cols[1]).sum() > 12
    if both > 0.85 and min(share) > 0.15 and greyish and distinct:
        return [tuple(int(v) for v in c) for c in cols]
    return None


def shade_count(rgba: np.ndarray, coverage: float = 0.95) -> int:
    """How many distinct shades (16 levels per channel) cover most of the solid art. Flat art
    needs a handful; shading, glows, gradients and photos need many."""
    op = rgba[..., 3] > 200
    rgb = rgba[..., :3].astype(np.int16)
    core = op.copy()
    for axis in (0, 1):
        for shift in (1, -1):
            core &= np.roll(op, shift, axis=axis) & (np.abs(rgb - np.roll(rgb, shift, axis=axis)).sum(axis=2) < 24)
    if core.sum() < 100:
        return 0
    q = rgb[core] // 16
    _, c = np.unique(q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2], return_counts=True)
    c = np.sort(c)[::-1]
    return int(np.searchsorted(np.cumsum(c) / c.sum(), coverage) + 1)


def off_palette(rgba: np.ndarray, dpi: float, colours: int = 8, tol: int = 40, max_dpi: float = 200):
    """Share of the solid art that is far from its main colours: stitch texture, shading and
    photo detail. Flat art, even detailed, sits on a few colours apart from thin edges.
    Returns (share 0..1, mask of those pixels at the measured resolution) or (0.0, None)."""
    a = resample_rgba(rgba, int(max(rgba.shape[:2]) * max_dpi / dpi)) if dpi > max_dpi else rgba
    solid = ndi.binary_erosion(a[..., 3] > 200, iterations=2)
    if solid.sum() < 100:
        return 0.0, None
    px = a[..., :3][solid]
    q = Image.fromarray(px.reshape(1, -1, 3).astype(np.uint8)).quantize(colours, method=Image.Quantize.MEDIANCUT)
    d = np.abs(np.asarray(q.convert("RGB"), np.int16)[0] - px.astype(np.int16)).sum(1)
    far = d > tol
    mask = np.zeros(solid.shape, bool)
    mask[solid] = far
    return float(far.mean()), mask


def knock_out_background(rgba: np.ndarray, colour, tol: float = 30.0, min_art_frac: float = 0.002,
                         edge_only: bool = True):
    """Make the background colour transparent. edge_only: only where it connects to the canvas
    edge (the colour is also used in the art); otherwise everywhere, including inside letters.
    Returns (new rgba, fraction of the canvas that was background) or (rgba, 0.0) when
    removing it would leave almost nothing (the art itself is a solid block)."""
    # MuPDF renders partly transparent pixels premultiplied; undo that before comparing colours.
    alpha = rgba[..., 3:4].astype(np.float32)
    rgb = np.where(alpha > 0, rgba[..., :3] * (255.0 / np.maximum(alpha, 1)), 0).clip(0, 255)
    colours = colour if isinstance(colour, list) else [colour]
    near = np.zeros(rgba.shape[:2], bool)
    for c in colours:
        near |= np.abs(rgb - np.array(c, np.float32)).sum(axis=2) <= tol
    near &= rgba[..., 3] > 8
    if not near.any():
        return rgba, 0.0
    if edge_only:
        lab, n = ndi.label(near)
        edge = np.unique(np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]]))
        bg = np.isin(lab, edge[edge > 0])
    else:
        bg = near
    art_frac = np.mean((rgba[..., 3] > 8) & ~bg)
    if art_frac < min_art_frac:
        return rgba, 0.0
    out = rgba.copy()
    out[bg, 3] = 0
    return out, float(bg.mean())


def hex_colour(c) -> str:
    return "#%02x%02x%02x" % tuple(c)


# ----------------------------------------------------------- thin features
def thin_features(alpha: np.ndarray, dpi: float, thr_in: float, max_dpi: float = 400.0, stats: dict | None = None):
    """Find lines/shapes narrower than thr_in at print size.

    Returns (mask at input resolution or None, min width found in inches or None).
    Morphological opening with a disc of the threshold width (done with two
    distance transforms, which is fast at any size) removes everything thinner
    than the threshold; what's left over is the thin part. Tiny leftovers at
    sharp corners of thick shapes are ignored by requiring a minimum length.
    """
    factor = min(1.0, max_dpi / dpi)
    a = resample_alpha(alpha, factor)
    work_dpi = dpi * factor
    mask = a > 127
    if not mask.any():
        return None, None
    thr_px = thr_in * work_dpi
    r = thr_px / 2.0
    dist = ndi.distance_transform_edt(mask)
    core = dist > r
    opened = ndi.distance_transform_edt(~core) <= r + 0.5 if core.any() else np.zeros_like(mask)
    thin = mask & ~opened
    if not thin.any():
        return None, None
    labels, n = ndi.label(thin, structure=np.ones((3, 3)))
    objs = ndi.find_objects(labels)
    max_dist = ndi.maximum(dist, labels, index=np.arange(1, n + 1))
    min_len = max(4.0, 3.0 * thr_px)
    keep_ids, widths = [], []
    for i, sl in enumerate(objs):
        if sl is None:
            continue
        span = np.hypot(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start)
        if span >= min_len:
            keep_ids.append(i + 1)
            widths.append(2.0 * max_dist[i])
    if not keep_ids:
        return None, None
    keep = np.isin(labels, keep_ids)
    min_w_in = float(min(widths)) / work_dpi
    if stats is not None:
        art_px = max(1, mask.sum())
        stats["thin_pct"] = 100.0 * keep.sum() / art_px
        # Is each thin piece part of a much bigger solid shape? Then it loses definition but still
        # shows (Matt, 2026-12-11). Pieces standing on their own are the ones that drop out.
        whole, _ = ndi.label(mask, structure=np.ones((3, 3)))
        core_area = np.bincount(whole[opened & mask].ravel(), minlength=whole.max() + 1)
        thin_area = ndi.sum(thin, labels, index=keep_ids)
        iso_px, iso_w, att_px = 0, [], 0
        for lid, ta, w in zip(keep_ids, thin_area, widths):
            sl = objs[lid - 1]
            sub = labels[sl] == lid
            parent = np.bincount(whole[sl][sub]).argmax()
            if core_area[parent] >= 4 * ta:
                att_px += ta
            else:
                iso_px += ta
                iso_w.append(w)
        stats["attached_pct"] = 100.0 * att_px / art_px
        stats["isolated_pct"] = 100.0 * iso_px / art_px
        stats["isolated_min_in"] = float(min(iso_w)) / work_dpi if iso_w else None
    grown = ndi.binary_dilation(keep, iterations=max(2, int(thr_px)))
    if factor < 1:
        grown = np.asarray(Image.fromarray(grown.astype(np.uint8) * 255).resize(
            (alpha.shape[1], alpha.shape[0]), Image.NEAREST)) > 0
    return grown, min_w_in


# ----------------------------------------------------------------- colours
def count_colours(rgba: np.ndarray, merge_de: float = 10.0, min_share: float = 0.002):
    """Approximate ink colour count for raster art (anti-aliasing ignored).
    Only pixels from the solid middle of a colour area count: edge pixels blend two colours
    (or the art and its old background) and would otherwise show up as extra colours."""
    opaque = rgba[..., 3] > 200
    rgb = rgba[..., :3].astype(np.int16)
    core = opaque.copy()
    for axis in (0, 1):
        for shift in (1, -1):
            nb_rgb = np.roll(rgb, shift, axis=axis)
            nb_op = np.roll(opaque, shift, axis=axis)
            core &= nb_op & (np.abs(rgb - nb_rgb).sum(axis=2) < 24)
    use = core if core.sum() >= 0.2 * max(1, opaque.sum()) else opaque
    px = rgba[use][:, :3]
    if len(px) == 0:
        return 0, []
    if len(px) > 300_000:
        px = px[np.random.default_rng(0).choice(len(px), 300_000, replace=False)]
    img = Image.fromarray(px.reshape(-1, 1, 3).astype(np.uint8), "RGB")
    q = img.quantize(colors=32, method=Image.Quantize.MEDIANCUT)
    pal = np.array(q.getpalette()[: 32 * 3]).reshape(-1, 3)
    counts = sorted(q.getcolors(), reverse=True)
    clusters: list[list] = []  # [lab, rgb, count]
    for cnt, idx in counts:
        rgb = pal[idx]
        lab = rgb2lab(rgb.reshape(1, 1, 3) / 255.0)[0, 0]
        for c in clusters:
            if np.linalg.norm(c[0] - lab) < merge_de:
                c[2] += cnt
                break
        else:
            clusters.append([lab, rgb, cnt])
    total = sum(c[2] for c in clusters)
    kept = [(tuple(int(v) for v in c[1]), c[2] / total) for c in clusters if c[2] / total >= min_share]
    return len(kept), kept


def merge_vector_colours(colours: dict, merge_de: float = 3.0) -> list[str]:
    """Collapse near-identical vector colours (same ink written as RGB and CMYK)."""
    spots = [k for k, v in colours.items() if v is None and k.startswith("spot:")]
    labs: list[tuple[str, np.ndarray]] = []
    for k, rgb in colours.items():
        if rgb is None:
            continue
        lab = rgb2lab(np.clip(np.array(rgb, dtype=float), 0, 1).reshape(1, 1, 3))[0, 0]
        # Plain black and rich black (or any very dark neutral) print from one black screen
        # (Matt, 2026-12-11).
        if lab[0] < 20 and np.hypot(lab[1], lab[2]) < 10 and any(o[0] < 20 and np.hypot(o[1], o[2]) < 10 for _, o in labs):
            continue
        if all(np.linalg.norm(lab - other) >= merge_de for _, other in labs):
            labs.append((k, lab))
    return spots + [k for k, _ in labs]


def split_inks(rgba: np.ndarray, inks):
    """Yield (hex, alpha) for each ink: opaque pixels nearest that ink colour. With inks None
    (or one ink) the whole design's alpha is used. A one-pixel majority filter keeps
    anti-aliased edges between two inks from reading as thin slivers (it also drops
    one-pixel lines, which are far under 1 pt at the working resolution)."""
    alpha = rgba[..., 3]
    if not inks or len(inks) == 1:
        yield (hex_colour(inks[0]) if inks else "all"), alpha
        return
    rgb = rgba[..., :3].astype(np.int32)
    best = np.full(alpha.shape, np.iinfo(np.int32).max, np.int32)
    idx = np.zeros(alpha.shape, np.uint8)
    for i, c in enumerate(inks):
        d = ((rgb - np.array(c, np.int32)) ** 2).sum(-1)
        closer = d < best
        best[closer], idx[closer] = d[closer], i
    del best
    opaque = alpha > 127
    for i, c in enumerate(inks):
        m = ndi.median_filter((opaque & (idx == i)).astype(np.uint8), size=3).astype(bool)
        if m.any():
            yield hex_colour(c), m.astype(np.uint8) * 255


def tiny_dots(alpha: np.ndarray, dpi: float, max_in: float, max_dpi: float = 400.0, mask_out: list | None = None):
    """Separate pieces whose equivalent diameter and span are both under max_in (stipple,
    halftone and speckle texture). Returns the list of diameters in inches. With mask_out,
    appends a boolean mask of the dots (at the working resolution) for highlighting."""
    factor = min(1.0, max_dpi / dpi)
    a = resample_alpha(alpha, factor) > 127
    work_dpi = dpi * factor
    lab, n = ndi.label(a, structure=np.ones((3, 3)))
    if n == 0:
        return []
    areas = np.bincount(lab.ravel())[1:]
    objs = ndi.find_objects(lab)
    lim = max_in * work_dpi
    out, ids = [], []
    for i, sl in enumerate(objs):
        if sl is None or areas[i] < 2:   # single pixels are render noise
            continue
        d = 2 * np.sqrt(areas[i] / np.pi)
        span = max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start)
        if d < lim and span < 2 * lim:
            out.append(d / work_dpi)
            ids.append(i + 1)
    if mask_out is not None and ids:
        mask_out.append(np.isin(lab, ids))
    return out


def shrink_mask(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Downsize a mask so any marked pixel survives (tiny dots would vanish with NEAREST)."""
    img = Image.fromarray(mask.astype(np.uint8) * 255).resize(size, Image.BOX)
    return np.asarray(img) > 0


def all_white(rgba: np.ndarray) -> bool:
    opaque = rgba[..., 3] > 200
    if not opaque.any():
        return False
    return bool(np.percentile(rgba[opaque][:, :3].min(axis=1), 2) > 235)


def split_white(rgba: np.ndarray, min_channel: int = 235):
    """Split the art's alpha into pure-white and coloured parts. Pixels touching white are
    counted as white so anti-aliased edges of white shapes don't read as thin coloured lines."""
    alpha = rgba[..., 3]
    white = (rgba[..., :3].min(axis=2) >= min_channel) & (alpha > 127)
    near = ndi.binary_dilation(white, iterations=1)
    white_a = np.where(near, alpha, 0).astype(alpha.dtype)
    colour_a = np.where(near, 0, alpha).astype(alpha.dtype)
    return white_a, colour_a


def isolated_thin(rgba: np.ndarray, dpi: float, white_thr_in: float, colour_thr_in: float,
                  max_dpi: float = 400.0, white_share: float = 0.8, hold_span_in: float = 0.5):
    """DTF: find separate pieces of art that are thin all the way through.

    Width is measured across every colour that touches (a black outline on a yellow fill
    counts as one piece), and a thin part attached to a thicker shape is fine because the
    thick part holds it down (Matt, 2026-12-10). A piece is white if most of it is white.
    A thin piece at least hold_span_in across has enough to hold on (Waaywood table at 10").
    Returns (mask or None, list of (is_white, width_in), coloured dot widths in inches).
    Dots are coloured specks too small to count as lines: halftone dots.
    """
    factor = min(1.0, max_dpi / dpi)
    small = resample_rgba(rgba, int(max(rgba.shape[:2]) * factor)) if factor < 1 else rgba
    work_dpi = dpi * small.shape[1] / rgba.shape[1]
    mask = small[..., 3] > 127
    if not mask.any():
        return None, [], []
    white = small[..., :3].min(axis=2) >= 253           # pure #FFFFFF only; anything else gets choked
    dist = ndi.distance_transform_edt(mask)
    labels, n = ndi.label(mask, structure=np.ones((3, 3)))
    idx = np.arange(1, n + 1)
    widths = 2.0 * ndi.maximum(dist, labels, idx) / work_dpi
    wshare = ndi.mean(white, labels, idx)
    objs = ndi.find_objects(labels)
    keep, found, dots = [], [], []
    for i, sl in enumerate(objs):
        if sl is None:
            continue
        is_white = wshare[i] >= white_share
        thr = white_thr_in if is_white else colour_thr_in
        span_in = np.hypot(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start) / work_dpi
        if widths[i] >= thr:
            continue
        if span_in < 3 * thr:                            # specks and dots, not lines
            if not is_white:
                dots.append(float(widths[i]))
        elif span_in < hold_span_in:
            keep.append(i + 1)
            found.append((bool(is_white), float(widths[i])))
    if not keep:
        return None, [], dots
    m = ndi.binary_dilation(np.isin(labels, keep), iterations=max(2, int(colour_thr_in * work_dpi)))
    if m.shape != rgba.shape[:2]:
        m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize(
            (rgba.shape[1], rgba.shape[0]), Image.NEAREST)) > 0
    return m, found, dots


# ------------------------------------------------------- semi-transparency
def soft_alpha(alpha: np.ndarray, dpi: float, edge_tol_px_300: float, band=(10, 245)):
    """Split semi-transparent pixels into normal anti-aliased edges and soft areas.

    Measured at 300 DPI. A semi-transparent pixel counts as 'soft' when the
    fade from opaque to clear around it is wider than the edge tolerance.
    Returns (soft mask at input resolution, soft % of art area, any soft pixels).
    """
    # Measure at the file's own resolution. Shrinking fine line art to 300 DPI first blurs thin
    # strokes into semi-transparent grey and reads normal edges as soft (Gonna Have To Bleed).
    factor = min(1.0, 5000.0 / max(alpha.shape))
    a = resample_alpha(alpha, factor) if factor < 1 else alpha
    # Normal anti-aliasing is 1 to 2 of the file's own pixels at any print size; low resolution
    # is the resolution check's job, so the tolerance isn't scaled by DPI.
    tol = edge_tol_px_300 * max(factor, 0.5)
    lo, hi = band
    # Art is cropped tight, so everything past the image edge is clear. Pad with
    # clear pixels so edge pixels measure their fade correctly.
    pad = 3
    a = np.pad(a, pad)
    semi = (a > lo) & (a < hi)
    art = a > lo
    if not art.any() or not semi.any():
        return None, 0.0
    d_op = ndi.distance_transform_edt(a < hi)
    d_cl = ndi.distance_transform_edt(a > lo)
    fade = d_op + d_cl
    soft = (semi & (fade > tol + 1.0))[pad:-pad, pad:-pad]
    pct = 100.0 * soft.sum() / art.sum()
    if factor < 1 and soft.any():
        soft = np.asarray(Image.fromarray(soft.astype(np.uint8) * 255).resize(
            (alpha.shape[1], alpha.shape[0]), Image.NEAREST)) > 0
    return (soft if soft.any() else None), float(pct)


def soft_beyond_edges(alpha: np.ndarray, edge_px: float = 2.0, band=(10, 245), max_side: int = 5000):
    """Semi-transparent pixels more than edge_px of the file's own pixels away from solid art.
    Normal anti-aliasing (1 to 2 px) is ignored at any print size; what's left is real
    softness: glows, feathered edges, smoke, wispy tips. Returns (mask or None, % of art)."""
    factor = min(1.0, max_side / max(alpha.shape))
    a = resample_alpha(alpha, factor) if factor < 1 else alpha
    lo, hi = band
    art = a > lo
    semi = art & (a < hi)
    if not semi.any():
        return None, 0.0
    d = ndi.distance_transform_edt(a < hi)            # distance to the nearest solid pixel
    soft = semi & (d > edge_px * max(factor, 0.5))
    pct = 100.0 * soft.sum() / max(1, art.sum())
    if not soft.any():
        return None, 0.0
    if factor < 1:
        soft = np.asarray(Image.fromarray(soft.astype(np.uint8) * 255).resize(
            (alpha.shape[1], alpha.shape[0]), Image.NEAREST)) > 0
    return soft, float(pct)


# -------------------------------------------------------------------- gamut
def _find_cmyk_profile() -> str | None:
    env = os.environ.get("CMYK_PROFILE")
    if env and os.path.exists(env):
        return env
    candidates = [
        "/usr/share/color/icc/ghostscript/default_cmyk.icc",
        "/usr/share/ghostscript/iccprofiles/default_cmyk.icc",
    ]
    gs = shutil.which("gswin64c") or shutil.which("gs")
    if gs:
        candidates.append(os.path.join(os.path.dirname(os.path.dirname(gs)), "iccprofiles", "default_cmyk.icc"))
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


@functools.lru_cache(maxsize=1)
def _gamut_transforms():
    path = _find_cmyk_profile()
    if not path:
        return None
    srgb = ImageCms.createProfile("sRGB")
    cmyk = ImageCms.getOpenProfile(path)
    intent = ImageCms.Intent.RELATIVE_COLORIMETRIC
    return (ImageCms.buildTransform(srgb, cmyk, "RGB", "CMYK", intent),
            ImageCms.buildTransform(cmyk, srgb, "CMYK", "RGB", intent), os.path.basename(path))


def out_of_gamut(rgba: np.ndarray, delta_e_max: float):
    """Round-trip through CMYK; flag colours that shift more than delta_e_max."""
    t = _gamut_transforms()
    if t is None:
        return None, None, None
    to_cmyk, to_rgb, profile = t
    small = resample_rgba(rgba, 900)
    rgb = Image.fromarray(np.ascontiguousarray(small[..., :3]), "RGB")
    back = ImageCms.applyTransform(ImageCms.applyTransform(rgb, to_cmyk), to_rgb)
    lab1 = rgb2lab(np.asarray(rgb) / 255.0)
    lab2 = rgb2lab(np.asarray(back) / 255.0)
    de = deltaE_ciede2000(lab1, lab2)
    opaque = small[..., 3] > 128
    # Blacks and greys print fine on DTF even when the generic profile can't match RGB's
    # deepest black, so neutrals are never flagged (Matt, 2026-12-10).
    neutral = np.hypot(lab1[..., 1], lab1[..., 2]) < 12
    very_dark = lab1[..., 0] < 25                     # deep navy, dark olive shadows: still print dark
    oog = (de > delta_e_max) & opaque & ~neutral & ~very_dark
    pct = 100.0 * oog.sum() / max(1, opaque.sum())
    if oog.any():
        oog = np.asarray(Image.fromarray(oog.astype(np.uint8) * 255).resize(
            (rgba.shape[1], rgba.shape[0]), Image.NEAREST)) > 0
    return (oog if oog.any() else None), float(pct), profile


# ----------------------------------------------------------------- outputs
def png_data_uri(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def preview_image(rgba: np.ndarray, max_side: int = 1600) -> Image.Image:
    return Image.fromarray(resample_rgba(rgba, max_side), "RGBA")


def mask_overlay(mask: np.ndarray, size: tuple[int, int], hatch: bool = False) -> Image.Image:
    """hatch: for large areas (texture), draw diagonal stripes so the art stays visible.
    Otherwise thicken the mask so hairline areas stay visible on the preview."""
    m = np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).resize(size, Image.NEAREST)) > 0
    if hatch:
        yy, xx = np.indices(m.shape)
        m &= ((xx + yy) // max(3, size[0] // 150)) % 3 == 0
    else:
        m = ndi.binary_dilation(m, iterations=max(1, size[0] // 400))
    m = Image.fromarray(m.astype(np.uint8) * 255)
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    overlay.paste(Image.new("RGBA", size, HIGHLIGHT), (0, 0), m)
    return overlay


def box_overlay(boxes_px: list[tuple], size: tuple[int, int]) -> Image.Image:
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    lw = max(3, size[0] // 300)
    for x0, y0, x1, y1 in boxes_px:
        draw.rectangle([x0 - lw, y0 - lw, x1 + lw, y1 + lw], outline=HIGHLIGHT, width=lw)
    return overlay


def tint(overlay: Image.Image, status: str) -> Image.Image:
    """Recolour an overlay for its check status: pink for fail, amber for attention."""
    r, g, b, a = STATUS_COLOURS[status]
    alpha = np.asarray(overlay.getchannel("A"))
    out = np.zeros(alpha.shape + (4,), np.uint8)
    out[..., :3] = (r, g, b)
    out[..., 3] = np.where(alpha > 0, a, 0)
    return Image.fromarray(out, "RGBA")


def marked(preview: Image.Image, overlays: list[tuple[str, Image.Image]]) -> Image.Image:
    """Preview with every highlight laid on top; fail drawn over attention."""
    out = preview.convert("RGBA")
    for status in ("attention", "fail"):
        for st, ov in overlays:
            if st == status:
                out = Image.alpha_composite(out, ov)
    return out


def on_grey(rgba: np.ndarray, max_side: int = 1568) -> bytes:
    """Art composited on mid grey so white ink is visible, as PNG bytes."""
    img = preview_image(rgba, max_side)
    bg = Image.new("RGBA", img.size, (128, 128, 128, 255))
    bg.alpha_composite(img)
    buf = io.BytesIO()
    bg.convert("RGB").save(buf, "PNG")
    return buf.getvalue()
