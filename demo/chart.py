"""demo/out/chart.html: input tokens per day, with vs without the toolgraph plugin (grouped bars,
hover tooltips, table view, light/dark)."""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "out"

HTML = """<!doctype html><html><head><meta charset="utf-8"><title>toolgraph: tokens per day</title>
<style>
.viz-root{color-scheme:light;--surface-1:#ffffff;--text-primary:#191919;--text-secondary:#666666;--grid:#e6e6e6;
 --series-1:#257de0;--series-2:#f47230;font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
 background:var(--surface-1);color:var(--text-primary);padding:24px;max-width:900px;margin:auto}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
 --surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#333333;--series-1:#338ced;--series-2:#e76624}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;
 --grid:#333333;--series-1:#338ced;--series-2:#e76624}
body{margin:0;background:var(--surface-1)}
h1{font-size:20px;margin:0 0 4px} .sub{color:var(--text-secondary);margin:0 0 20px}
.tiles{display:flex;gap:16px;margin-bottom:20px;flex-wrap:wrap}
.tile{border:1px solid var(--grid);border-radius:8px;padding:12px 16px;min-width:150px}
.tile .v{font-size:28px;font-weight:600} .tile .l{color:var(--text-secondary);font-size:12px}
.legend{display:flex;gap:16px;margin:0 0 8px;color:var(--text-secondary);font-size:13px}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
svg text{fill:var(--text-secondary);font-size:12px}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);border:1px solid var(--grid);border-radius:6px;
 padding:8px 10px;font-size:12px;box-shadow:0 2px 8px rgba(0,0,0,.15);display:none;color:var(--text-primary)}
table{border-collapse:collapse;margin-top:16px;font-size:13px;width:100%}
td,th{border-bottom:1px solid var(--grid);padding:4px 8px;text-align:right} td:first-child,th:first-child{text-align:left}
details{margin-top:12px;color:var(--text-secondary)}
</style></head><body><div class="viz-root">
<h1>Same morning queue every day, with and without the learning tool graph</h1>
<p class="sub">Claude Code + Haiku 5.5, 294 MCP tools, 5 tickets per request across 12 services. Input tokens per day (all prompt tokens, cached or not), mean of <span id="nrep"></span> independent runs; thin lines show the range.</p>
<div class="tiles" id="tiles"></div>
<div class="legend"><span><span class="sw" style="background:var(--series-1)"></span>Without plugin (Claude Code tool search)</span>
<span><span class="sw" style="background:var(--series-2)"></span>With toolgraph plugin</span></div>
<svg id="c" width="100%" viewBox="0 0 860 340" role="img" aria-label="Input tokens per day, with and without the plugin"></svg>
<div id="tip"></div>
<details><summary>Table view</summary><table id="t"></table></details>
</div>
<script>
const D = __DATA__;
const W=860,H=340,L=56,R=10,T=24,B=40, svg=document.getElementById('c'), tip=document.getElementById('tip');
const days=D.days, n=days.length, max=Math.ceil(Math.max(...days.flatMap(d=>[d.plain?.hi||0,d.toolgraph?.hi||0]))*1.08/100000)*100000;
const y=v=>T+(H-T-B)*(1-v/max), TT=T+8, gw=(W-L-R)/n, bw=Math.min(28,gw*0.32);
let s='';
for(let k=0;k<=4;k++){const v=max*k/4, yy=y(v); s+=`<line x1="${L}" x2="${W-R}" y1="${yy}" y2="${yy}" stroke="var(--grid)"/>`+
 `<text x="${L-8}" y="${yy+4}" text-anchor="end">${Math.round(v/1000)}k</text>`;}
const bar=(x,v,col,attrs)=>{const yy=y(v),h=H-B-yy,r=Math.min(4,h);
 return `<path d="M${x},${H-B} V${yy+r} Q${x},${yy} ${x+r},${yy} H${x+bw-r} Q${x+bw},${yy} ${x+bw},${yy+r} V${H-B} Z" fill="${col}" ${attrs}/>`;};
days.forEach((d,i)=>{const cx=L+gw*i+gw/2;
 if(d.plain) s+=bar(cx-bw-1,d.plain.in,'var(--series-1)',`data-i="${i}" data-c="plain"`);
 if(d.toolgraph) s+=bar(cx+1,d.toolgraph.in,'var(--series-2)',`data-i="${i}" data-c="toolgraph"`);
 s+=`<text x="${cx}" y="${H-B+18}" text-anchor="middle">Day ${i+1}</text>`;
 if(d.plain&&d.toolgraph&&i>0){const p=Math.round(100*(d.toolgraph.in-d.plain.in)/d.plain.in);
  s+=`<text x="${cx}" y="${y(Math.max(d.plain.hi,d.toolgraph.hi))-6}" text-anchor="middle" style="fill:var(--text-primary)">${p>0?'+':''}${p}%</text>`;}
 s+=`<rect x="${cx-gw/2}" y="${T}" width="${gw}" height="${H-T-B}" fill="transparent" data-i="${i}" class="hit"/>`;});
days.forEach((d,i)=>{const cx=L+gw*i+gw/2;[[d.plain,cx-bw/2-1],[d.toolgraph,cx+bw/2+1]].forEach(([r,x])=>{if(r&&r.n>1)
 s+=`<line x1="${x}" x2="${x}" y1="${y(r.hi)}" y2="${y(r.lo)}" stroke="var(--text-secondary)" stroke-width="1.5"/>`;});});
svg.innerHTML=s; document.getElementById('nrep').textContent=D.repeats;
const fmt=r=>r?`${(r.in/1000).toFixed(0)}k tokens (range ${(r.lo/1000).toFixed(0)}–${(r.hi/1000).toFixed(0)}k, ${r.n} runs) · ${r.turns} turns · ${r.searches} searches · ${r.done}/5 done`:'–';
svg.querySelectorAll('.hit').forEach(el=>{el.addEventListener('mousemove',e=>{const d=days[+el.dataset.i];
 tip.innerHTML=`<b>Day ${+el.dataset.i+1}</b><br><span class="sw" style="background:var(--series-1)"></span>Without: ${fmt(d.plain)}<br>`+
 `<span class="sw" style="background:var(--series-2)"></span>With: ${fmt(d.toolgraph)}`+(d.toolgraph&&d.toolgraph.sugg?`<br>Graph preloaded ${d.toolgraph.sugg} tools`:'');
 tip.style.display='block';tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';});
 el.addEventListener('mouseleave',()=>tip.style.display='none');});
document.getElementById('tiles').innerHTML=D.tiles.map(t=>`<div class="tile"><div class="v">${t.v}</div><div class="l">${t.l}</div></div>`).join('');
document.getElementById('t').innerHTML='<tr><th>Day</th><th>Without: tokens</th><th>turns</th><th>searches</th><th>With: tokens</th><th>turns</th><th>searches</th><th>preloaded</th></tr>'+
 days.map((d,i)=>`<tr><td>${i+1}</td><td>${d.plain?d.plain.in.toLocaleString():'–'}</td><td>${d.plain?.turns??'–'}</td><td>${d.plain?.searches??'–'}</td>`+
 `<td>${d.toolgraph?d.toolgraph.in.toLocaleString():'–'}</td><td>${d.toolgraph?.turns??'–'}</td><td>${d.toolgraph?.searches??'–'}</td><td>${d.toolgraph?.sugg??'–'}</td></tr>`).join('');
</script></body></html>"""


def load(name):
    p = OUT / name / "trace.jsonl"
    return {json.loads(l)["day"]: json.loads(l) for l in open(p)} if p.exists() else {}


def _agg(rs: list[dict]) -> dict:
    m = lambda k: sum(r[k] for r in rs) / len(rs)
    return {"in": round(m("input_tokens")), "lo": min(r["input_tokens"] for r in rs),
            "hi": max(r["input_tokens"] for r in rs), "n": len(rs),
            "turns": round(m("turns"), 1), "searches": round(m("searches"), 1), "calls": round(m("n_calls"), 1),
            "done": round(sum(r["writes"]["done"] for r in rs) / len(rs), 1),
            "sugg": round(sum(len(r["suggested"]) for r in rs) / len(rs)), "cost": m("cost")}


def main(tags=None):
    tags = tags or sorted({d.name.split("plain")[1] for d in OUT.glob("plain*") if (d / "trace.jsonl").exists()})
    runs = {c: [load(c + t) for t in tags] for c in ("plain", "toolgraph")}
    n = max(len(r) for rs in runs.values() for r in rs)
    days = []
    for d in range(n):
        e = {}
        for c, rs in runs.items():
            got = [r[d] for r in rs if d in r]
            if got:
                e[c] = _agg(got)
        days.append(e)
    both = [d for d in days[1:] if "plain" in d and "toolgraph" in d]
    tiles = []
    if both:
        p, t = sum(d["plain"]["in"] for d in both), sum(d["toolgraph"]["in"] for d in both)
        pc, tc = sum(d["plain"]["cost"] for d in both), sum(d["toolgraph"]["cost"] for d in both)
        tiles.append({"v": f"{100 * (t - p) / p:+.0f}%", "l": f"input tokens, days 2–{n} (with vs without)"})
        tiles.append({"v": f"{100 * (tc - pc) / pc:+.0f}%", "l": "cost with prompt caching, days 2+"})
        tiles.append({"v": f"{sum(d['plain']['searches'] for d in both) / len(both):.1f} → "
                           f"{sum(d['toolgraph']['searches'] for d in both) / len(both):.1f}",
                      "l": "tool searches per day (avg, days 2+)"})
        tiles.append({"v": f"{sum(d['plain']['done'] for d in both) / len(both):.1f} / {sum(d['toolgraph']['done'] for d in both) / len(both):.1f}",
                      "l": "items done of 5, without / with"})
    out = OUT / "chart.html"
    out.write_text(HTML.replace("__DATA__", json.dumps({"days": days, "tiles": tiles, "repeats": len(tags)})))
    print(out, "repeats:", tags)


if __name__ == "__main__":
    import sys
    main(sys.argv[1:] or None)
