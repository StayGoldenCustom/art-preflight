"""Run Preflight on calibration/<method>/incoming at 4x4" and 10x10" (fit on the long side).
Usage: python run_dtf.py [method]   (dtf, screenprint; default dtf)
Writes <method>/out/results.json and the preview/marked images for the review pages."""
import base64, json, sys, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
from preflight.engine import run_preflight  # noqa: E402

METHOD = sys.argv[1] if len(sys.argv) > 1 else "dtf"
D = Path(__file__).parent / METHOD
OUT = D / "out"
SIZES = {"4x4": ("box_4x4", 4.0), "10x10": ("wide_12", 10.0)}


def fit(r0):
    w, h = r0["final_size_in"]["w"], r0["final_size_in"]["h"]
    return w >= h


def run(f: Path):
    data = f.read_bytes()
    probe = run_preflight(data, f.name, METHOD, "box_4x4", use_vision=False)
    if "final_size_in" not in probe:
        return {"error": probe.get("summary") or probe.get("verdict"), "probe": probe.get("checks")}
    wide = fit(probe)
    res = {}
    for label, (preset, side) in SIZES.items():
        r = run_preflight(data, f.name, METHOD, preset, use_vision=False,
                          target_width_in=side if wide else None, target_height_in=None if wide else side)
        stem = f"{f.stem}__{label}"
        for k in ("marked", "preview"):
            if k in r["images"]:
                (OUT / f"{stem}__{k}.png").write_bytes(base64.b64decode(r["images"][k].split(",", 1)[1]))
        res[label] = {"verdict": r["verdict"], "size": r["final_size_in"], "dpi": r.get("dpi") or r.get("effective_dpi"),
                      "checks": [{k: c[k] for k in ("id", "label", "status", "detail")} for c in r["checks"]],
                      "marked": f"{stem}__marked.png" if "marked" in r["images"] else None,
                      "preview": f"{stem}__preview.png"}
    return res


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[2:]  # optional: re-run just these files, keep the rest of results.json
    rf = OUT / "results.json"
    allr = json.loads(rf.read_text(encoding="utf-8")) if only and rf.exists() else {}
    for f in sorted((D / "incoming").iterdir()):
        if only and not any(o in f.name for o in only):
            continue
        try:
            allr[f.name] = run(f)
        except Exception as e:
            allr[f.name] = {"error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-600:]}
    (OUT / "results.json").write_text(json.dumps(allr, indent=1), encoding="utf-8")
    for n, r in allr.items():
        print("\n##", n)
        if "error" in r: print("  ERROR", r["error"]); continue
        for s, x in r.items():
            print(f"  [{s}] {x['verdict']}  {x['size']}")
            for c in x["checks"]:
                if c["status"] in ("fail", "attention", "not_checked", "cannot_check"):
                    print(f"     {c['status']:11} {c['id']}: {c['detail'][:120]}")
