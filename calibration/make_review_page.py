"""Build calibration/embroidery/bad_examples/review/ex<N>.html: the logo, what Preflight
measures today, and Claude's notes (from notes.json), for reviewing one example with Matt."""
import base64, html, io, json, sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
from preflight.engine import run_preflight  # noqa: E402

BE = Path(__file__).parent / "embroidery" / "bad_examples"
OUT = BE / "review"
ICON = {"fail": "❌", "attention": "⚠️", "pass": "✅", "not_checked": "⏸"}


def page(n: int):
    notes = json.loads((BE / "notes.json").read_text(encoding="utf-8"))[str(n)]
    f = BE / f"{n + 1}.png"
    w, h = Image.open(f).size
    r = run_preflight(f.read_bytes(), f.name, "embroidery", "box_4x4", use_vision=False,
                      target_width_in=3.5 if w >= h else None, target_height_in=None if w >= h else 3.5)
    img = r["images"].get("marked") or r["images"]["preview"]
    orig = "data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()
    rows = "".join(f"<tr class='{c['status']}'><td>{ICON.get(c['status'], '')}</td><td>{html.escape(c['label'])}</td>"
                   f"<td>{html.escape(c['detail'])}</td></tr>"
                   for c in r["checks"] if c["status"] in ("fail", "attention"))
    items = "".join(f"<li><b>{html.escape(t)}</b> <span class='sev {s.split()[0].lower()}'>{html.escape(s)}</span>"
                    f"<br>{html.escape(d)}</li>" for t, s, d in notes["issues"])
    gaps = "".join(f"<li>{html.escape(g)}</li>" for g in notes.get("gaps", []))
    q = html.escape(notes.get("question", ""))
    fw, fh = r["final_size_in"]["w"], r["final_size_in"]["h"]
    doc = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><title>{n} of 14: {html.escape(notes['name'])}</title>
<style>
body{{font:15px/1.45 system-ui,Segoe UI,sans-serif;margin:24px;color:#1d1d1f;background:#fafafa}}
h1{{font-size:22px;margin:0 0 4px}} .sub{{color:#666;margin-bottom:18px}}
.imgs{{display:flex;gap:18px;flex-wrap:wrap;margin-bottom:20px}}
figure{{margin:0;background:#fff;border:1px solid #ddd;border-radius:10px;padding:10px}}
figure img{{max-height:340px;max-width:440px;display:block;background:repeating-conic-gradient(#eee 0 25%,#fff 0 50%) 0 0/16px 16px}}
figcaption{{font-size:13px;color:#555;margin-top:6px}}
.cols{{display:grid;grid-template-columns:1.25fr 1fr;gap:22px}} @media(max-width:900px){{.cols{{grid-template-columns:1fr}}}}
section{{background:#fff;border:1px solid #ddd;border-radius:10px;padding:14px 18px}}
h2{{font-size:16px;margin:0 0 10px}} ol{{padding-left:20px;margin:0}} li{{margin-bottom:10px}}
.sev{{font-size:12px;padding:1px 7px;border-radius:9px;margin-left:4px;white-space:nowrap}}
.sev.fail{{background:#ffd6ea;color:#a3005a}} .sev.attention{{background:#ffe9b8;color:#8a5a00}} .sev.note{{background:#e8e8e8;color:#444}}
table{{border-collapse:collapse;width:100%;font-size:14px}} td{{padding:6px;border-bottom:1px solid #eee;vertical-align:top}}
.q{{margin-top:18px;background:#eef5ff;border:1px solid #bcd6ff;border-radius:10px;padding:12px 16px}}
</style></head><body>
<h1>{n} of 14: {html.escape(notes['name'])}</h1>
<div class='sub'>Embroidery, checked at {fw}" x {fh}" (3.5" on the long side). Rules {r['rules_version']}. Pink = fail, amber = needs attention.</div>
<div class='imgs'><figure><img src='{orig}'><figcaption>As supplied ({w} x {h} px)</figcaption></figure>
<figure><img src='{img}'><figcaption>What Preflight sees (background removed, highlights)</figcaption></figure></div>
<div class='cols'><section><h2>What I see</h2><ol>{items}</ol></section>
<section><h2>What Preflight flags today</h2><table>{rows or "<tr><td>Nothing flagged.</td></tr>"}</table>
{"<h2 style='margin-top:14px'>Gaps this shows</h2><ul>" + gaps + "</ul>" if gaps else ""}</section></div>
{"<div class='q'><b>Question for you:</b> " + q + "</div>" if q else ""}
</body></html>"""
    OUT.mkdir(exist_ok=True)
    (OUT / f"ex{n}.html").write_text(doc, encoding="utf-8")
    (OUT / "index.html").write_text(f"<meta http-equiv='refresh' content='0; url=ex{n}.html'>", encoding="utf-8")


if __name__ == "__main__":
    page(int(sys.argv[1]))
