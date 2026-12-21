"""Watch the Dropbox print folders and check new files (Matt, 2026-12-11).

Each run looks at the top level of each watched folder (subfolders are skipped) and checks
files added or changed since the last run. Only these checks (Matt's list):

  Screen print: clipping masks, pattern fills, fonts not outlined.
  DTF: soft edges at 10x10; if flagged, again at 4x4, and only if still flagged it's an
       alert. Also semi-transparency over the allowed area (checked at 10x10).

Anything flagged is queued in alerts.json. At the end of each run the unsent alerts are posted
to Matt by the Art Tools Slack app through an incoming webhook (link saved in slack_webhook.txt,
never committed), so they arrive as a DM that notifies. Before 2026-12-21 a Claude task posted them
as Matt himself, which landed in his notes-to-self DM with no notification. Report: watch/report.html.

The first run only takes a snapshot of what's already there, so the thousands of existing
files aren't checked. Files still syncing (changed in the last 2 minutes) wait for the next run.

Usage: python watch_folders.py              (check new files, then post unsent alerts to Slack)
       python watch_folders.py --notify     (only post unsent alerts to Slack)
       python watch_folders.py --test-slack (post a test message to check the webhook)
       python watch_folders.py --alerts     (print unsent alerts as JSON)
       python watch_folders.py --mark-sent  (mark all alerts sent)
       python watch_folders.py --rebuild    (just rebuild report.html)
"""
import base64
import html
import json
import sys
import time
import traceback
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "service"))
from preflight.engine import run_preflight  # noqa: E402

DROPBOX = Path.home() / "Dropbox" / "02 PRINTING"   # was 00 PRINTING until the folder was renamed (Dec 2026)
FOLDERS = {
    "screenprint": DROPBOX / "Vectors for SCREEN PRINT",
    "dtf": DROPBOX / "DTF Print Files",
}
EXTS = {".ai", ".pdf", ".eps", ".svg", ".png", ".jpg", ".jpeg", ".psd"}
SIZES = {"4x4": ("box_4x4", 4.0), "10x10": ("wide_12", 10.0)}
SETTLE_S = 120
MAX_PER_RUN = 60          # a big drop of files is worked through over several runs
STATE = HERE / "state.json"
RESULTS = HERE / "results.json"
OUT = HERE / "out"
LOG = HERE / "watch.log"
ALERTS = HERE / "alerts.json"
SP_CHECKS = ("clipping_masks", "pattern_fills", "live_text")
DTF_EDGE = "edge_semi_transparency"
DTF_AREA = "large_semi_transparent_area"
TITLE = {"screenprint": "Screen print", "dtf": "DTF"}
WEBHOOK = HERE / "slack_webhook.txt"   # Art Tools incoming webhook link (gitignored)


def log(msg):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


def load(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def listing(folder: Path):
    return {f.name: f.stat().st_mtime for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in EXTS and not f.name.startswith(".")}


def _run(data, name, method, preset, side, wide):
    return run_preflight(data, name, method, preset, use_vision=False,
                         target_width_in=side if wide else None, target_height_in=None if wide else side)


def _save(r, stamp, label):
    src = r["images"].get("marked") or r["images"].get("preview")
    if not src:
        return None
    img = f"{stamp}__{label}.png"
    (OUT / img).write_bytes(base64.b64decode(src.split(",", 1)[1]))
    return img


def _flagged(r, ids):
    return [{k: c[k] for k in ("id", "label", "status", "detail")}
            for c in r["checks"] if c["id"] in ids and c["status"] in ("fail", "attention", "cannot_check")]


def check(method: str, f: Path) -> dict:
    """Returns {"runs": {label: {...}}, "alerts": [check, ...]}."""
    data = f.read_bytes()
    probe = run_preflight(data, f.name, method, "box_4x4", use_vision=False)
    if "final_size_in" not in probe:
        return {"error": probe.get("summary") or probe.get("verdict") or "Couldn't read the file."}
    stamp = f"{int(time.time())}_{abs(hash(f.name)) % 10**6}"
    if method == "screenprint":
        # structure checks don't depend on size
        flags = _flagged(probe, SP_CHECKS)
        return {"runs": {"4x4": {"size": probe["final_size_in"], "image": _save(probe, stamp, "4x4"), "checks": flags}},
                "alerts": flags}
    wide = probe["final_size_in"]["w"] >= probe["final_size_in"]["h"]
    big = _run(data, f.name, method, "wide_12", 10.0, wide)
    runs = {"10x10": {"size": big["final_size_in"], "image": _save(big, stamp, "10x10"),
                      "checks": _flagged(big, (DTF_EDGE, DTF_AREA))}}
    alerts = _flagged(big, (DTF_AREA,))
    if _flagged(big, (DTF_EDGE,)):
        small = _run(data, f.name, method, "box_4x4", 4.0, wide)
        edge4 = _flagged(small, (DTF_EDGE,))
        runs["4x4"] = {"size": small["final_size_in"], "image": _save(small, stamp, "4x4"), "checks": edge4}
        alerts += [dict(c, detail=c["detail"] + " (flagged at 10x10 and again at 4x4)") for c in edge4]
    return {"runs": runs, "alerts": alerts}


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
        for label, r in it["result"]["runs"].items():
            s = r["size"]
            lis = "".join(f"<li><b>{html.escape(c['label'])}</b> ({c['status']}): {html.escape(c['detail'])}</li>"
                          for c in r["checks"]) or "<li>Nothing flagged.</li>"
            img = f"<img src='out/{r['image']}'>" if r["image"] else ""
            cols.append(f"<div class='col'><h3>{label}\" ({s['w']}\" x {s['h']}\")</h3>{img}<ul>{lis}</ul></div>")
        rows.append(f"<section>{head}<div class='cols'>{''.join(cols)}</div></section>")
    doc = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><title>Preflight folder watch</title>
<style>body{{font:14px system-ui;margin:24px;max-width:1300px}} section{{border-top:1px solid #ccc;padding:12px 0}}
.meta{{color:#666}} .cols{{display:flex;gap:16px}} .col{{flex:1}} img{{max-width:100%;max-height:360px;background:#808080}}
h2{{margin:0 0 4px;font-size:17px}} h3{{font-size:14px}}</style></head><body>
<h1>Preflight folder watch</h1><p>New files in the screen print folder (masks, pattern fills, fonts) and
the DTF folder (soft edges at 10x10 then 4x4, semi-transparent areas). No AI review. Newest first. Last updated {datetime.now():%Y-%m-%d %H:%M}.</p>
{''.join(rows) or '<p>No new files yet.</p>'}</body></html>"""
    (HERE / "report.html").write_text(doc, encoding="utf-8")


def slack_post(text: str) -> bool:
    """Post to Matt via the Art Tools webhook. Returns True if Slack accepted it."""
    if not WEBHOOK.exists():
        log("no slack_webhook.txt, alerts stay queued")
        return False
    url = WEBHOOK.read_text(encoding="utf-8").strip()
    if not url.startswith("https://hooks.slack.com/"):
        log("slack_webhook.txt doesn't hold a Slack webhook link")
        return False
    req = urllib.request.Request(url, data=json.dumps({"text": text}).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ok = r.status == 200
    except Exception as e:
        log(f"slack post failed: {type(e).__name__}: {e}")
        return False
    log("slack post ok" if ok else "slack post refused")
    return ok


def _short(detail: str) -> str:
    """The Account Executive explanation without the customer quote, kept short."""
    d = detail.split(' For the customer: "')[0]
    extra = " (flagged at 10x10 and again at 4x4)" if "flagged at 10x10 and again at 4x4" in detail else ""
    return (d if len(d) <= 220 else d[:217].rsplit(" ", 1)[0] + "...") + extra


def notify():
    q = load(ALERTS, [])
    todo = [a for a in q if not a["sent"]]
    if not todo:
        return
    n = len(todo)
    lines = [f"*Preflight folder watch: {n} file{'s' if n != 1 else ''} need{'s' if n == 1 else ''} a look*"]
    for title in ("Screen print", "DTF"):
        group = [a for a in todo if a["method"] == title]
        if group:
            lines.append(f"\n*{title}*")
            for a in group:
                lines.append(f"*{a['file']}*")
                for i in a["items"]:
                    st = {"fail": "fail", "attention": "needs attention"}.get(i["status"], "couldn't check")
                    lines.append(f"• {i['label']} ({st}): {_short(i['detail'])}")
    lines.append("\nFull report: Art Preflight\\watch\\report.html on Matt's PC.")
    if slack_post("\n".join(lines)):
        for a in todo:
            a["sent"] = True
        ALERTS.write_text(json.dumps(q, indent=1), encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if "--test-slack" in sys.argv:
        print("sent" if slack_post("Preflight folder watch: test message. Alerts will arrive here.") else
              "not sent, see watch.log")
        return
    if "--notify" in sys.argv:
        notify()
        return
    if "--rebuild" in sys.argv:
        report()
        return
    if "--alerts" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps([a for a in load(ALERTS, []) if not a["sent"]], indent=1, ensure_ascii=False))
        return
    if "--mark-sent" in sys.argv:
        q = load(ALERTS, [])
        for a in q:
            a["sent"] = True
        ALERTS.write_text(json.dumps(q, indent=1), encoding="utf-8")
        return
    state = load(STATE, {})
    items = load(RESULTS, [])
    now = time.time()
    done = 0
    for method, folder in FOLDERS.items():
        if not folder.exists():
            log(f"missing folder {folder}")
            # Tell Matt (once until it's sent), so a renamed folder isn't silently skipped.
            q = load(ALERTS, [])
            if not any(a.get("file") == folder.name and not a.get("sent") for a in q):
                q.append({"file": folder.name, "method": TITLE[method], "folder": str(folder), "sent": False,
                          "checked": f"{datetime.now():%Y-%m-%d %H:%M}",
                          "items": [{"label": "Watched folder", "status": "cannot_check",
                                     "detail": f"The folder {folder} wasn't found, so nothing in it was checked. "
                                               "It may have been renamed or moved."}]})
                ALERTS.write_text(json.dumps(q[-500:], indent=1), encoding="utf-8")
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
            if result.get("alerts") or "error" in result:
                q = load(ALERTS, [])
                q.append({"file": name, "method": TITLE[method], "folder": folder.name, "sent": False,
                          "checked": f"{datetime.now():%Y-%m-%d %H:%M}",
                          "items": result.get("alerts") or [{"label": "File", "status": "cannot_check",
                                                             "detail": result["error"]}]})
                ALERTS.write_text(json.dumps(q[-500:], indent=1), encoding="utf-8")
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
    notify()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(traceback.format_exc()[-800:])
        slack_post(f"Preflight folder watch couldn't run: {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
        raise
