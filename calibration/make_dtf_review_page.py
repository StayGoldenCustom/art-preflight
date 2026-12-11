"""Usage: python make_dtf_review_page.py <n> [method]. Build calibration/<method>/review/ex<N>.html for reviewing one DTF file with Matt:
the art, Preflight's highlights at 4x4" and 10x10", the checks it flagged, and Claude's notes (dtf/notes.json).
Run run_dtf.py first."""
import base64, html, json, sys
from pathlib import Path

METHOD = sys.argv[2] if len(sys.argv) > 2 else "dtf"
D = Path(__file__).parent / METHOD
O, OUT = D / "out", D / "review"
ICON = {"fail": "❌", "attention": "⚠️", "pass": "✅", "not_checked": "⏸", "cannot_check": "⏸"}
DTF_ORDER = ["Hooked On BJJ white text logo - DFT.pdf", "stoked pizza.eps", "Adam Cousins coumac farms.pdf",
         "Canadian Golfing Club Main Logo - DFT WHITE.pdf", "WAAYWOOD back print crewnecks.ai",
         "Milford House photo.png", "Caseley Brothers.png", "MacDonald Christmas Vacation.png",
         "Gonna Have To Bleed.png"]


TITLE = {"dtf": "DTF", "screenprint": "Screen print"}[METHOD]


def order():
    if METHOD == "dtf":
        return DTF_ORDER
    f = D / "order.json"
    return json.loads(f.read_text()) if f.exists() else sorted(json.loads((O / "results.json").read_text()))


def uri(p):
    return "data:image/png;base64," + base64.b64encode((O / p).read_bytes()).decode()


def page(n: int):
    ORDER = order()
    name = ORDER[n - 1]
    r = json.loads((O / "results.json").read_text())[name]
    notes = json.loads((D / "notes.json").read_text(encoding="utf-8")).get(str(n), {})
    cols = ""
    for s in ("4x4", "10x10"):
        x = r[s]
        rows = "".join(f"<tr><td>{ICON.get(c['status'], '')}</td><td>{html.escape(c['label'])}</td>"
                       f"<td>{html.escape(c['detail'])}</td></tr>"
                       for c in x["checks"] if c["status"] in ("fail", "attention"))
        mine = "".join(f"<li><b>{html.escape(t)}</b> <span class='sev {k}'>{html.escape(lab)}</span><br>{html.escape(d)}</li>"
                       for t, k, lab, d in notes.get(s, []))
        cols += f"""<section><h2>At {s}" (checked at {x['size']['w']}" x {x['size']['h']}")
        <span class='verdict {x['verdict']}'>{ICON.get(x['verdict'], '')} {x['verdict']}</span></h2>
        <figure><img src='{uri(x['marked'] or x['preview'])}'><figcaption>Pink = fail, amber = needs attention</figcaption></figure>
        <h3>Preflight flags</h3><table>{rows or "<tr><td>Nothing flagged.</td></tr>"}</table>
        <h3>What I see</h3><ol>{mine or "<li>Agree with Preflight.</li>"}</ol></section>"""
    gen = "".join(f"<li>{html.escape(g)}</li>" for g in notes.get("general", []))
    q = html.escape(notes.get("question", ""))
    doc = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><title>{TITLE} {n} of {len(ORDER)}: {html.escape(name)}</title>
<style>
body{{font:15px/1.45 system-ui,Segoe UI,sans-serif;margin:24px;color:#1d1d1f;background:#fafafa}}
h1{{font-size:22px;margin:0 0 4px}} .sub{{color:#666;margin-bottom:16px}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:20px}} @media(max-width:1000px){{.cols{{grid-template-columns:1fr}}}}
section,.box{{background:#fff;border:1px solid #ddd;border-radius:10px;padding:14px 18px}}
h2{{font-size:17px;margin:0 0 10px;display:flex;justify-content:space-between}} h3{{font-size:14px;margin:14px 0 6px;color:#444}}
figure{{margin:0}} figure img{{max-width:100%;max-height:420px;display:block;margin:auto;background:#808080}}
figcaption{{font-size:12px;color:#666;text-align:center;margin-top:4px}}
table{{border-collapse:collapse;width:100%;font-size:13.5px}} td{{padding:5px;border-bottom:1px solid #eee;vertical-align:top}}
ol{{padding-left:20px;margin:0}} li{{margin-bottom:8px}}
.sev{{font-size:12px;padding:1px 7px;border-radius:9px;white-space:nowrap}}
.sev.fail{{background:#ffd6ea;color:#a3005a}} .sev.attention{{background:#ffe9b8;color:#8a5a00}} .sev.note{{background:#e8e8e8;color:#444}} .sev.false{{background:#dff3e4;color:#1d6b33}}
.verdict{{font-size:14px;font-weight:normal}}
.box{{margin-top:18px}} .q{{margin-top:18px;background:#eef5ff;border:1px solid #bcd6ff;border-radius:10px;padding:12px 16px}}
</style></head><body>
<h1>{TITLE} {n} of {len(ORDER)}: {html.escape(name)}</h1>
<div class='sub'>Preflight rules as live today. Shown on mid grey so white art is visible. Each size is checked on its own.</div>
<div class='cols'>{cols}</div>
{"<div class='box'><h2>Both sizes</h2><ul>" + gen + "</ul></div>" if gen else ""}
{"<div class='q'><b>Question for you:</b> " + q + "</div>" if q else ""}
</body></html>"""
    OUT.mkdir(exist_ok=True)
    (OUT / f"ex{n}.html").write_text(doc, encoding="utf-8")
    (OUT / "index.html").write_text(f"<meta http-equiv='refresh' content='0; url=ex{n}.html'>", encoding="utf-8")


if __name__ == "__main__":
    page(int(sys.argv[1]))
