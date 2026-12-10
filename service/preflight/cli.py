"""Run preflight on a local file.

    python -m preflight.cli path/to/art.png --method dtf --size wide_12 --out results/
    python -m preflight.cli art.ai --method screenprint --size box_4x4 --no-vision
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

from .engine import run_preflight


def main():
    p = argparse.ArgumentParser()
    p.add_argument("file")
    p.add_argument("--method", required=True, choices=["screenprint", "dtf", "embroidery"])
    p.add_argument("--size", required=True, choices=["box_4x4", "wide_12", "hat"])
    p.add_argument("--width", type=float, help="Final width in inches (optional)")
    p.add_argument("--height", type=float, help="Final height in inches (optional)")
    p.add_argument("--out", help="Folder for result.json and images")
    p.add_argument("--no-vision", action="store_true", help="Skip the Claude visual review")
    a = p.parse_args()

    path = Path(a.file)
    result = run_preflight(path.read_bytes(), path.name, a.method, a.size, use_vision=not a.no_vision,
                           target_width_in=a.width, target_height_in=a.height)
    images = result.pop("images", {})
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        for name, uri in images.items():
            (out / f"{name}.png").write_bytes(base64.b64decode(uri.split(",", 1)[1]))
        (out / "result.json").write_text(json.dumps(result, indent=2))
    result["images"] = sorted(images)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
