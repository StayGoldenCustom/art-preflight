"""Watch the Dropbox print folders and Preflight new files (Matt, 2026-12-11).

Each run: look at the top level of each watched folder (subfolders are skipped), and run
Preflight on any file added or changed since the last run, at 4x4" and 10x10" (long side
fitted), the same way the calibration did. Results go to watch/out/ and the report page
watch/report.html (newest first). Nothing is sent anywhere.

The first run only takes a snapshot of what's already there, so the thousands of existing
files aren't checked. Files still syncing (changed in the last 2 minutes) wait for the next run.

Usage: python watch_folders.py            (normal run, e.g. from Task Scheduler)
       python watch_folders.py --rebuild  (just rebuild report.html)
"""
import base64
import html
import json
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "service"))
from preflight.engine import run_preflight  # noqa: E402

DROPBOX = Path.home() / "Dropbox" / "00 PRINTING"
FOLDERS = {
    "screenprint": DROPBOX / "Vectors for SCREEN PRINT",
    "dtf": DROPBOX / "DTF Print Files",
}
EXTS = {".ai", ".pdf", ".eps", ".svg", ".png", ".jpg", ".jpeg", ".psd"}
SIZES = {"4x4": ("box_4x4", 4.0), "10x10": ("wide_12", 10.0)}
SETTLE_S = 120
MAX_PER_RUN = 20          # a big drop of files is worked through over several runs
STATE = HERE / "state.json"
RESULTS = HERE / "results.json"
OUT = HERE / "out"
LOG = HERE / "watch.log"
TITLE = {"screenprint": "Screen print", "dtf": "DTF"}


def log(msg):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


def load(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def listing(folder: Path):
    return {f.name: f.stat().st_mtime for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in EXTS and not f.name.startswith(".")}


def check(method: str, f: Path) -> dict:
    data = f.read_bytes()
    probe = run_preflight(data, f.name, method, "box_4x4", use_vision=False)
    if "final_size_in" not in probe:
        return {"error": probe.get("summary") or probe.get("verdict") or "Couldn't read the file."}
    wide = probe["final_size_in"]["w"] >= probe["final_size_in"]["h"]
    res = {}
    stamp = f"{int(time.time())}_{abs(hash(f.name)) % 10**6}"
    for label, (preset, side) in SIZES.items():
        r = run_preflight(data, f.name, method, preset, use_vision=False,
                          target_width_in=side if wide else None, target_height_in=None if wide else side)
        img = None
        src = r["images"].get("marked") or r["images"].get("preview")
        if src:
            img = f"{stamp}__{label}.png"
            (OUT / img).write_bytes(base64.b64decode(src.split(",", 1)[1]))
        res[label] = {"verdict": r["verdict"], "size": r["final_size_in"], "image": img,
                      "checks": [{k: c[k] for k in ("label", "status", "detail")}
                                 for c in r["checks"] if c["status"] in ("fail", "attention", "cannot_check")]}
    return res


ICON = {"pass": "✅ pass", "attention": "⚠️ needs attention", "fail": "❌ fail", "cannot_check": "⏸ can't check"}


def report():
    items = load(RESULTS, [])
    rows = []
    for it in items:
        head = (f"<h2>{html.escape(it['file'])}</h2><div class='meta'>{TITLE[it['method']]} · "
                f"{html.escape(it['folder'])} · checked {it['checked']}</div>")
        if "error" in it["result"]:
            rows.append(f"<section>{head}<p>⏸ {html.escape(it['result']['error'])}</p></section>")
            continue
        cols = []
        for label, r in it["result"].items():
            s = r["size"]
            lis = "".join(f"<li><b>{html.escape(c['label'])}</b> ({c['status']}): {html.escape(c['detail'])}</li>"
                          for c in r["checks"]) or "<li>Nothing flagged.</li>"
            img = f"<img src='out/{r['image']}'>" if r["image"] else ""
            cols.append(f"<div class='col'><h3>{label}\" ({s['w']}\" x {s['h']}\"): "
                        f"{ICON.get(r['verdict'], r['verdict'])}</h3>{img}<ul>{lis}</ul></div>")
        rows.append(f"<section>{head}<div class='cols'>{''.join(cols)}</div></section>")
    doc = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><title>Preflight folder watch</title>
<style>body{{font:14px system-ui;margin:24px;max-width:1300px}} section{{border-top:1px solid #ccc;padding:12px 0}}
.meta{{color:#666}} .cols{{display:flex;gap:16px}} .col{{flex:1}} img{{max-width:100%;max-height:360px;background:#808080}}
h2{{margin:0 0 4px;font-size:17px}} h3{{font-size:14px}}</style></head><body>
<h1>Preflight folder watch</h1><p>New files in the screen print and DTF folders, checked at 4x4" and 10x10"
(no AI review). Newest first. Last updated {datetime.now():%Y-%m-%d %H:%M}.</p>
{''.join(rows) or '<p>No new files yet.</p>'}</body></html>"""
    (HERE / "report.html").write_text(doc, encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if "--rebuild" in sys.argv:
        report()
        return
    state = load(STATE, {})
    items = load(RESULTS, [])
    now = time.time()
    done = 0
    for method, folder in FOLDERS.items():
        if not folder.exists():
            log(f"missing folder {folder}")
            continue
        current = listing(folder)
        if method not in state:            # first run: snapshot only
            state[method] = current
            log(f"{method}: snapshot of {len(current)} existing files")
            continue
        seen = state[method]
        for name, mtime in sorted(current.items(), key=lambda kv: kv[1]):
            if seen.get(name) == mtime or now - mtime < SETTLE_S or done >= MAX_PER_RUN:
                continue
            try:
                result = check(method, folder / name)
            except Exception as e:
                result = {"error": f"{type(e).__name__}: {e}"}
                log(traceback.format_exc()[-800:])
            items.insert(0, {"file": name, "method": method, "folder": folder.name,
                             "checked": f"{datetime.now():%Y-%m-%d %H:%M}", "result": result})
            seen[name] = mtime
            done += 1
            log(f"{method}: checked {name}")
        # forget deleted files so a re-added file is checked again
        state[method] = {k: v for k, v in seen.items() if k in current}
    STATE.write_text(json.dumps(state), encoding="utf-8")
    RESULTS.write_text(json.dumps(items[:300], indent=1), encoding="utf-8")
    report()


if __name__ == "__main__":
    main()
