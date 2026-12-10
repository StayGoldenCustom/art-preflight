"""Structural checks on SVG source.

MuPDF's SVG-to-PDF conversion doesn't reliably keep clip paths, patterns or
opacity as separate objects, so those are read from the SVG XML directly.
Stroke widths, colours and rendering still come from the converted PDF.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

URL_RE = re.compile(r"url\(\s*['\"]?#([^)'\"]+)['\"]?\s*\)")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _style_props(el) -> dict:
    props = dict(el.attrib)
    style = el.attrib.get("style", "")
    for part in style.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            props[k.strip()] = v.strip()
    return props


def scan_svg(svg_bytes: bytes) -> dict:
    out = {"clips": 0, "masks": 0, "pattern_fills": 0, "gradients": 0,
           "transparency": [], "images": 0, "text": 0}
    try:
        root = ET.fromstring(svg_bytes)
    except ET.ParseError:
        out["error"] = "SVG could not be read."
        return out

    defs = {}
    for el in root.iter():
        el_id = el.attrib.get("id")
        if el_id:
            defs[el_id] = _local(el.tag)

    for el in root.iter():
        tag = _local(el.tag)
        props = _style_props(el)
        if tag == "image":
            out["images"] += 1
        if tag in ("text", "tspan") and (el.text or "").strip():
            out["text"] += 1
        if "clip-path" in props and props["clip-path"] != "none":
            out["clips"] += 1
        if "mask" in props and props["mask"] != "none":
            out["masks"] += 1
            out["transparency"].append("opacity mask")
        for attr in ("fill", "stroke"):
            m = URL_RE.search(props.get(attr, ""))
            if m:
                kind = defs.get(m.group(1), "")
                if kind == "pattern":
                    out["pattern_fills"] += 1
                elif kind in ("linearGradient", "radialGradient"):
                    out["gradients"] += 1
        for attr in ("opacity", "fill-opacity", "stroke-opacity"):
            if attr in props:
                try:
                    v = props[attr].strip()
                    val = float(v[:-1]) / 100 if v.endswith("%") else float(v)
                    if val < 0.999:
                        out["transparency"].append(f"{attr} {round(val * 100)}%")
                except ValueError:
                    pass
        blend = props.get("mix-blend-mode")
        if blend and blend != "normal":
            out["transparency"].append(f"blend mode {blend}")
    return out
