"""Write docs/index.html from data/map.json, then add the shared site chrome.

    python scripts/build_demo.py
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))
from demo_chrome import chrome  # noqa: E402
from mapper.teams import TEAM_LABEL, TEAMS, WORKFLOWS  # noqa: E402

REPO = "gtm-expansion-map"


def nd(x):
    """No em or en dashes in visible text, including quoted job posts and role titles."""
    if isinstance(x, str):
        return x.replace(" \u2014 ", ", ").replace("\u2014", ", ").replace(" \u2013 ", ", ").replace("\u2013", "-")
    if isinstance(x, list):
        return [nd(v) for v in x]
    if isinstance(x, dict):
        return {k: nd(v) for k, v in x.items()}
    return x


def slim(a: dict) -> dict:
    return nd(_slim(a))


def _slim(a: dict) -> dict:
    b = a.get("brief") or None
    if b and b.get("dropped"):
        b = {"dropped": b["dropped"]}
    teams = {}
    for k, t in a["teams"].items():
        teams[k] = {
            "status": t["status"], "n": len(t["roles"]), "tools": t["tools"],
            "roles": sorted({r["title"] for r in t["roles"]})[:8],
            "clay": t["clay"],
            "wf": {w: {kk: e[kk] for kk in ("quote", "role", "url", "posted")} for w, e in t["workflows"].items()},
        }
    return {"name": a["name"], "about": a.get("note", ""), "gtm": a["gtm_roles"], "open": a["open_roles"],
            "ats": (a.get("board") or {}).get("ats", ""), "teams": teams, "brief": b}


def team_bars(by_team: dict, n: int) -> str:
    """Stacked bar per team: accounts whose posts name Clay, hire for work Clay covers, or only hire."""
    w, row, left, barw = 640, 44, 150, 440
    h = row * len(TEAMS) + 34
    out = [f'<svg class="tb" viewBox="0 0 {w} {h}" role="img" aria-label="Accounts per team by what their job posts show">']
    for i, tm in enumerate(TEAMS):
        y = 8 + i * row
        c = by_team[tm]
        out.append(f'<text x="0" y="{y + 19}" class="tl">{TEAM_LABEL[tm]}</text>')
        x = left
        for key, cls in (("clay", "c"), ("fit", "f"), ("hiring", "h")):
            v = c[key]
            if not v:
                continue
            bw = barw * v / max(1, n)
            out.append(f'<rect x="{x:.1f}" y="{y + 4}" width="{bw:.1f}" height="22" rx="3" class="{cls}"><title>{v}</title></rect>')
            if bw > 18:
                out.append(f'<text x="{x + bw / 2:.1f}" y="{y + 19.5}" text-anchor="middle" class="v {cls}">{v}</text>')
            x += bw
        total = c["clay"] + c["fit"] + c["hiring"]
        out.append(f'<text x="{x + 8:.1f}" y="{y + 19.5}" class="tot">{total} of {n}</text>')
    out.append("</svg>")
    return "".join(out)


def main():
    d = json.loads(Path("data/map.json").read_text())
    c = d["counts"]
    accts = [slim(a) for a in d["accounts"]]
    n = len(accts)
    u = d.get("brief_usage") or {}
    run_date = dt.date.fromisoformat(d["generated"]).strftime("%B %-d, %Y")
    briefed = [a for a in accts if a["brief"] and not a["brief"].get("dropped")]
    dropped = [a for a in accts if a["brief"] and a["brief"].get("dropped")]
    clay_any = [a for a in accts if any(t["status"] == "clay" for t in a["teams"].values())]
    clay_and_fit = [a for a in clay_any if any(t["status"] == "fit" for t in a["teams"].values())]
    no_clay_fit = [a for a in accts if a not in clay_any and any(t["status"] == "fit" for t in a["teams"].values())]
    next_counts = {tm: sum(1 for a in briefed if a["brief"]["next_team"] == tm) for tm in TEAMS}
    top_next = max(TEAMS, key=lambda t: next_counts[t]) if briefed else None

    runs = d.get("brief_runs") or ([u] if u else [])
    if runs:
        tot = {k: sum(r.get(k, 0) for r in runs) for k in ("cost_usd", "input", "output", "cache_read", "briefs_written")}
        cost_html = (f'<p class="point">Writing the {len(briefed)} briefs on this page took {len(runs)} Message Batch run{"s" if len(runs) != 1 else ""} on '
                     f'{runs[-1].get("model", "Claude")} and cost <b>${tot["cost_usd"]:.2f}</b> in total, about ${tot["cost_usd"] / max(1, tot["briefs_written"]):.3f} per brief '
                     f'({tot["input"]:,} input and {tot["output"]:,} output tokens, {tot["cache_read"]:,} read from the prompt cache). '
                     "A brief is reused until its input changes, so a rerun only pays for accounts whose posts changed. "
                     "Finding boards and reading posts is code and costs nothing.</p>")
    else:
        cost_html = '<p class="point">No brief run yet in this data.</p>'

    hist = [f"run {i + 1} wrote {r.get('briefs_written', 0)} and dropped {len(r.get('dropped') or [])}"
            + (f" ({', '.join(r['dropped'])})" if r.get("dropped") else "") for i, r in enumerate(runs)]
    history_html = (f'<p class="cap">Brief runs so far: {"; ".join(hist)}. A dropped brief is rerun after the cause is fixed, and run 3 rewrote every brief after a review tightened the patterns and the prompt. '
                    'The ElevenLabs drop in run 1 was a false flag: the check read the verb "Segment" at the start of a step as the tool, '
                    'so the check now ignores such words at the start of a sentence.</p>') if runs else ""

    point = (f'<b>{len(clay_any)}</b> of {n} accounts have an open post that names Clay. '
             f'In <b>{len(clay_and_fit)}</b> of those, another team is hiring for work Clay covers and its posts do not name it. '
             f'<b>{len(no_clay_fit)}</b> more accounts describe that work with no post naming Clay at all.')
    if top_next:
        point += f' Across the {len(briefed)} briefs, the team picked most often to bring in next is <b>{TEAM_LABEL[top_next].lower()}</b> ({next_counts[top_next]}).'

    wf_rows = "".join(f"<li><b>{lab}</b></li>" for _, (lab, _) in WORKFLOWS.items())
    page = TEMPLATE
    for k, v in {
        "__DATA__": json.dumps({"accounts": accts, "teams": TEAMS, "labels": TEAM_LABEL,
                                "wf": {k: lab for k, (lab, _) in WORKFLOWS.items()}}, separators=(",", ":")).replace("</", "<\\/"),
        "__N__": str(n),
        "__CHECKED__": str(c["accounts_checked"]),
        "__NOBOARD__": ", ".join(c["without_board"]) or "none",
        "__GTM__": f'{c["gtm_roles"]:,}',
        "__OPEN__": f'{c["open_roles"]:,}',
        "__CLAY__": str(len(clay_any)),
        "__NOCLAY__": str(n - len(clay_any)),
        "__POINT__": point,
        "__BRIEFED__": str(len(briefed)),
        "__DROPPED__": str(len(dropped)),
        "__RUNDATE__": run_date,
        "__BARS__": team_bars(c["by_team"], n),
        "__WF__": wf_rows,
        "__COST__": cost_html,
        "__HISTORY__": history_html,
    }.items():
        page = page.replace(k, v)
    Path("docs").mkdir(exist_ok=True)
    Path("docs/index.html").write_text(chrome(page, REPO), encoding="utf-8")
    Path("docs/.nojekyll").write_text("")
    print("wrote docs/index.html:", n, "accounts,", len(briefed), "briefs")


TEMPLATE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GTM expansion map</title>
<meta name="description" content="Reads __N__ fast-growing software companies' open job posts, maps which go-to-market teams already name Clay, and drafts the first table for the team to bring in next.">
<style>
.head h1{margin:40px 0 14px}
.head .lead{max-width:42em}
.layout{display:grid;grid-template-columns:minmax(0,1fr) 270px;gap:56px;align-items:start;margin-top:8px}
.side{position:sticky;top:24px;margin-top:64px;display:grid;gap:22px;font-size:14px;color:var(--ink-2)}
.side h3{margin:0 0 6px;font:500 13px/1.3 var(--sans);color:var(--ink)}
.side p{margin:0}
.side nav a{display:block;padding:5px 0;color:var(--ink-2);text-decoration:none;border-bottom:1px solid var(--rule-soft)}
.side nav a:hover{color:var(--ink)}
.side pre{font-size:12px;margin:6px 0 0;white-space:pre-wrap}
.point{font-size:17px;max-width:40em;margin:0 0 14px}
.point b{font-weight:500}
.seg{display:flex;width:fit-content;max-width:100%;flex-wrap:wrap;gap:2px;padding:3px;border:1px solid var(--rule);border-radius:999px;margin:0;background:#f7f7f5}
.seg button{min-height:34px;padding:0 14px;border:0;border-radius:999px;background:transparent;color:var(--ink-2);font:500 14px/1 var(--sans);cursor:pointer}
.seg button span{font-weight:400;opacity:.8}
.seg button[aria-checked=true]{background:var(--ink);color:var(--paper)}

.map{margin:36px 0 0;border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;overflow:hidden}
.mtop{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px 24px;padding:16px 20px;border-bottom:1px solid var(--rule)}
.mtop p{margin:0;color:var(--ink-2);font-size:14px}
.mtop p b{color:var(--ink);font-weight:500}
.sum{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-bottom:1px solid var(--rule)}
.sum div{padding:16px 20px}
.sum div+div{border-left:1px solid var(--rule-soft)}
.sum b{display:block;font:300 36px/1 var(--serif);font-variant-numeric:tabular-nums}
.sum span{display:block;color:var(--ink-2);font-size:13px;line-height:1.35;margin-top:6px}

/* signature visual: account by team coverage grid */
.gridwrap{padding:14px 20px 6px;overflow-x:auto}
.cg{width:100%;table-layout:fixed;border-collapse:separate;border-spacing:0 4px;min-width:560px}
.cg th:first-child{width:34%}
.cg th+th{width:13.2%}
.cg th{font:400 11px/1.2 var(--mono);color:var(--ink-2);text-align:center;padding:0 4px 6px;letter-spacing:.03em}
.cg th:first-child{text-align:left}
.cg td{padding:0;text-align:center}
.cg td.nm{text-align:left;width:34%}
.cg tr.row{cursor:pointer}
.cg tr.row td{background:var(--paper);border-top:1px solid var(--rule-soft);border-bottom:1px solid var(--rule-soft)}
.cg tr.row td:first-child{border-left:1px solid var(--rule-soft);border-radius:10px 0 0 10px}
.cg tr.row td:last-child{border-right:1px solid var(--rule-soft);border-radius:0 10px 10px 0}
.cg tr.row:hover td{border-color:var(--rule)}
.cg tr.row[aria-selected=true] td{border-color:var(--ink);box-shadow:inset 0 1px 0 var(--ink),inset 0 -1px 0 var(--ink)}
.nmb{all:unset;display:block;padding:9px 12px;cursor:pointer;font:300 18px/1.15 var(--serif)}
.nmb:focus-visible{outline:2px solid var(--green);outline-offset:-2px;border-radius:10px}
.nmb small{display:block;font:400 12px/1.3 var(--sans);color:var(--ink-2);margin-top:2px}
.cell{display:inline-grid;place-items:center;width:30px;height:30px;border-radius:7px;position:relative;vertical-align:middle}
.cell.clay{background:var(--green);}
.cell.fit{border:2px solid var(--ink)}
.cell.hiring{background:var(--rule-soft, #e8e6e0)}
.cell.none{border:1.5px dashed var(--rule)}
.cell.next::after{content:"";width:10px;height:10px;border-radius:50%;background:var(--green)}
.cell.clay.next::after{background:var(--paper)}
.cell svg{width:14px;height:14px}
.legend{display:flex;flex-wrap:wrap;gap:8px 20px;padding:12px 20px;border-bottom:1px solid var(--rule-soft);color:var(--ink-2);font-size:13px;align-items:center}
.legend span{display:inline-flex;align-items:center;gap:7px}
.legend .cell{width:18px;height:18px;border-radius:5px}
.legend .cell.next::after{width:7px;height:7px}

/* detail */
.detail{border-top:1px solid var(--rule);background:var(--paper);padding:22px 24px}
.detail[hidden]{display:none}
.dhead{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px 20px}
.dhead h3{margin:0;font:300 28px/1.15 var(--serif)}
.dhead p{margin:0;color:var(--ink-2);font-size:14px}
.brief{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 28px;margin:18px 0 6px}
.brief div{min-width:0}
.brief h4,.dsec h4{margin:0 0 4px;font:500 12px/1.3 var(--mono);color:var(--ink-2);letter-spacing:.04em}
.brief p{margin:0;font-size:15px;line-height:1.45}
.brief .wide{grid-column:1/-1}
.nextb{display:inline-flex;align-items:center;min-height:26px;padding:0 11px;border-radius:999px;background:var(--green-wash);color:var(--green-deep, var(--green));font:500 12px/1 var(--mono);letter-spacing:.05em}
.steps{list-style:none;margin:8px 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;counter-reset:s}
.steps li{border:1px solid var(--rule);border-radius:12px;background:#f7f7f5;padding:12px 14px;counter-increment:s;min-width:0}
.steps li b{display:block;font:500 12px/1.3 var(--mono);margin-bottom:4px}
.steps li b::before{content:counter(s) ". ";color:var(--ink-2)}
.steps li span{font-size:14px;line-height:1.4}
.lands{font-size:14px;color:var(--ink-2);margin:10px 0 0}
.lands b{color:var(--ink);font-weight:500}
.dsec{margin-top:20px}
.tm{border-top:1px solid var(--rule-soft);padding:12px 0 4px}
.tm h5{margin:0 0 4px;font:500 14px/1.3 var(--sans);display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.tm h5 .cell{width:16px;height:16px;border-radius:4px}
.tm h5 .cell.next::after{width:6px;height:6px}
.tm .roles{color:var(--ink-2);font-size:13px;margin:0 0 6px}
.ev{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.ev li{padding-left:12px;border-left:2px solid var(--rule-soft)}
.ev b{font:500 12px/1.3 var(--mono);color:var(--ink-2)}
.ev q{display:block;font:300 italic 16px/1.45 var(--serif);margin:3px 0}
.ev small{color:var(--ink-2);font-size:12px}
.ev .cited{font:400 11px/1 var(--mono);border:1px solid var(--green);color:var(--green);border-radius:999px;padding:3px 7px;margin-left:6px;vertical-align:1px}
.dropped{color:var(--ink-2);font-size:14px;margin:14px 0 0}

.tbwrap{border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;padding:18px 18px 8px;overflow:hidden}
.tb{display:block;width:100%;height:auto}
.tb .tl{font:400 13px var(--sans);fill:var(--ink)}
.tb rect.c{fill:var(--green)}
.tb rect.f{fill:var(--paper);stroke:var(--ink);stroke-width:1.5}
.tb rect.h{fill:var(--rule)}
.tb .v{font:400 11px var(--mono)}
.tb .v.c{fill:var(--paper)}
.tb .v.f,.tb .v.h{fill:var(--ink)}
.tb .tot{font:400 11px var(--mono);fill:var(--ink-2)}
.cap{color:var(--ink-2);font-size:13px;margin:8px 0 0}
.wfl{columns:2;margin:6px 0 0;padding-left:1.2em;font-size:15px}
.checks{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:6px}
.checks div{border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;padding:16px 18px}
.checks b{display:block;font:300 30px/1 var(--serif);font-variant-numeric:tabular-nums}
.checks span{display:block;color:var(--ink-2);font-size:13px;margin-top:6px;line-height:1.4}
.checklist{margin:14px 0 0;padding-left:1.2em;font-size:15px}
@media (max-width:1000px){
 .layout{grid-template-columns:minmax(0,1fr);gap:0}
 .side{position:static;margin-top:48px}
}
@media (max-width:760px){
 .sum{grid-template-columns:repeat(2,minmax(0,1fr))}
 .sum div+div{border-left:0}
 .sum div{border-top:1px solid var(--rule-soft)}
 .brief{grid-template-columns:1fr}
 .checks{grid-template-columns:1fr}
 .wfl{columns:1}
 .detail{padding:18px}
 .gridwrap{padding:10px 8px 4px}
 .cg{min-width:0}
 .cg td.nm{width:auto}
 .nmb{font-size:15px;padding:8px}
 .nmb small{display:none}
 .cell{width:24px;height:24px;border-radius:6px}
 .cg th{font-size:10px;padding:0 1px 6px}
}
</style></head><body><main>

<div class="head">
<h1>GTM expansion map</h1>
<p class="lead">Reads the open job posts of __N__ fast-growing software companies, sorts them into go-to-market teams, and shows which teams' posts already name Clay and which are hiring for work Clay covers without naming it. For each account, Claude picks the team to bring in next and drafts a first table for that team from Clay's public building blocks, citing the posts it used.</p>
</div>

<section class="map" aria-labelledby="map-h">
  <div class="mtop">
    <div class="seg" role="radiogroup" aria-label="Which accounts to show" id="state">
      <button type="button" role="radio" aria-checked="true" data-s="all">All&nbsp; <span>__N__</span></button>
      <button type="button" role="radio" aria-checked="false" data-s="clay">A post names Clay&nbsp; <span>__CLAY__</span></button>
      <button type="button" role="radio" aria-checked="false" data-s="none">No post names Clay&nbsp; <span>__NOCLAY__</span></button>
    </div>
    <p id="map-h">Run of <b>__RUNDATE__</b>: <b>__GTM__</b> GTM roles read of <b>__OPEN__</b> open roles</p>
  </div>
  <div class="sum" id="sum" aria-live="polite"></div>
  <div class="legend">
    <span><i class="cell clay"></i>A post names Clay</span>
    <span><i class="cell fit"></i>Hiring for work Clay covers, no post names it</span>
    <span><i class="cell hiring"></i>Hiring, no such work described</span>
    <span><i class="cell none"></i>No open roles</span>
    <span><i class="cell fit next"></i>Suggested next team</span>
  </div>
  <div class="gridwrap"><table class="cg" id="grid"><thead></thead><tbody></tbody></table></div>
  <div class="detail" id="detail" hidden></div>
</section>

<div class="layout">
<div class="content">
  <h2 id="found">What the posts show</h2>
  <p class="point">__POINT__</p>
  <div class="tbwrap">__BARS__</div>
  <p class="cap">Accounts per team. Green: a post on that team names Clay. Outlined: the team is hiring for work Clay covers and none of its posts name it. Gray: hiring, but its posts describe none of that work.</p>

  <h2 id="how">How an account is read</h2>
  <p class="point">Code finds each company's public job board, keeps the sales, GTM ops, marketing, customer success and partnerships roles, and reads every sentence. A post "names Clay" when the word appears as the product (a capitalized whole word or the domain, and not a person's name). It also looks for the workflows Clay's own site lists, and keeps the first sentence for each, with its role, date and link:</p>
  <ul class="wfl">__WF__</ul>
  <p class="point" style="margin-top:14px">Nearly every sales and success post mentions prospecting, territories or renewals, so those alone do not mark a team. A team counts as hiring for work Clay covers when its posts describe at least one data or tooling workflow: enrichment, inbound scoring and routing, signals, account research, TAM and ABM targeting, or GTM automation. Sentences repeated across many of a company's posts (its about-us text or customer list) are skipped.</p>
  <p class="point">A post that names Clay shows a team uses it. A team that is hiring for the work without naming it may use something else, or nothing yet, so the map treats it as a question to ask the account team. This kind of work shows up at most accounts, so the map is a list to check against usage data and does not rank accounts.</p>

  <h2 id="checks">How a brief is checked</h2>
  <p class="point">Claude reads only one account's teams, roles, tools and quoted sentences. Code checks every brief before it is shown.</p>
  <div class="checks">
    <div><b>__BRIEFED__</b><span>briefs on this page passed every check</span></div>
    <div><b>__DROPPED__</b><span>briefs dropped for failing one</span></div>
  </div>
  __HISTORY__
  <ul class="checklist">
    <li>Every cited quote exists for that account, and at least one comes from the team it picks.</li>
    <li>The team it picks has open roles and, when any team describes data or tooling work without naming Clay, is one of those teams.</li>
    <li>Every number in digits and every GTM tool it names appears in its input.</li>
    <li>The table uses only Clay's public building blocks, has 3 to 5 steps, and every field stays inside its word limit.</li>
  </ul>

  <h2 id="cost">What a run costs</h2>
  __COST__
</div>

<aside class="side" aria-label="About this build">
  <nav aria-label="On this page"><a href="#map-h">Accounts</a><a href="#found">What the posts show</a><a href="#how">How an account is read</a><a href="#checks">How a brief is checked</a><a href="#cost">What a run costs</a></nav>
  <div><h3>Data</h3><p>All public, nothing synthetic. __CHECKED__ hand-picked fast-growing software and AI product companies; job posts from the public Ashby, Greenhouse and Lever APIs on the run date. No board found for: __NOBOARD__. Clay's building blocks and workflows are taken from its public website. Briefs are written by Claude from the quoted posts only; no company here is shown as a customer.</p></div>
  <div><h3>Run it yourself</h3><p>Python 3.12. The brief step needs an Anthropic API key; the rest needs no key.</p><pre>pip install -r requirements.txt
python -m mapper.run --no-brief
python scripts/build_demo.py</pre></div>
  <div><a class="pill" href="https://github.com/pg2342-hub/gtm-expansion-map">Code on GitHub</a></div>
</aside>
</div>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const P=JSON.parse(document.getElementById('data').textContent);
const D=P.accounts,T=P.teams,L=P.labels,W=P.wf;
const SHORT={sales:"SALES",gtm_ops:"GTM OPS",marketing:"MKTG",cs:"CS",partnerships:"PARTNERS"};
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const ok=a=>a.brief&&!a.brief.dropped;
const hasClay=a=>Object.values(a.teams).some(t=>t.status==="clay");
const SETS={all:D,clay:D.filter(hasClay),none:D.filter(a=>!hasClay(a))};
const fmt=d=>d?new Date(d+"T12:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric",timeZone:"UTC"}):"date not shown";
let state="all",sel=null;
function cellCls(a,tm){const t=a.teams[tm];let c=t?t.status:"none";if(ok(a)&&a.brief.next_team===tm)c+=" next";return c}
function cellLabel(a,tm){const t=a.teams[tm];const base=!t?"no open roles":t.status==="clay"?"a post names Clay":t.status==="fit"?"hiring for work Clay covers, no post names it":"hiring, no such work described";return `${L[tm]}: ${base}${ok(a)&&a.brief.next_team===tm?", suggested next team":""}`}
function summary(){
 const s=SETS[state];
 const fit=s.filter(a=>Object.values(a.teams).some(t=>t.status==="fit")).length;
 document.getElementById('sum').innerHTML=
  `<div><b>${s.length}</b><span>accounts in this view</span></div>`+
  `<div><b>${s.filter(hasClay).length}</b><span>with a post that names Clay</span></div>`+
  `<div><b>${fit}</b><span>with a team hiring for work Clay covers, unnamed</span></div>`+
  `<div><b>${s.filter(ok).length}</b><span>with a next-team brief</span></div>`;
}
function grid(){
 const g=document.getElementById('grid');
 g.tHead.innerHTML=`<tr><th scope="col">Account</th>${T.map(t=>`<th scope="col" title="${L[t]}">${SHORT[t]}</th>`).join('')}</tr>`;
 g.tBodies[0].innerHTML=SETS[state].map(a=>{const i=D.indexOf(a);
  return `<tr class="row" data-i="${i}" aria-selected="${sel===i}"><td class="nm"><button class="nmb" type="button" aria-controls="detail" aria-expanded="${sel===i}">${esc(a.name)}<small>${a.gtm} GTM role${a.gtm===1?"":"s"}</small></button></td>`+
   T.map(t=>`<td><span class="cell ${cellCls(a,t)}" role="img" aria-label="${esc(cellLabel(a,t))}" title="${esc(cellLabel(a,t))}"></span></td>`).join('')+`</tr>`}).join('');
 g.querySelectorAll('tr.row').forEach(r=>r.addEventListener('click',()=>show(+r.dataset.i)));
}
function evItem(id,label,e,cited){return `<li><b>${esc(label)}</b>${cited.has(id)?'<span class="cited">CITED</span>':''}<q>${esc(e.quote)}</q><small>${esc(e.role)}, posted ${fmt(e.posted)}. <a href="${esc(e.url)}" rel="noopener">Job post</a></small></li>`}
function show(i,scroll=true){
 sel=sel===i?null:i;
 document.querySelectorAll('#grid tr.row').forEach(r=>{const on=+r.dataset.i===sel;r.setAttribute('aria-selected',String(on));r.querySelector('.nmb').setAttribute('aria-expanded',String(on))});
 const det=document.getElementById('detail');
 if(sel===null){det.hidden=true;return}
 const a=D[sel],b=a.brief;
 const cited=new Set(ok(a)?b.evidence_ids:[]);
 let h=`<div class="dhead"><h3>${esc(a.name)}</h3><p>${esc(a.about)}. ${a.gtm} GTM roles of ${a.open} open roles${a.ats?`, on ${a.ats[0].toUpperCase()+a.ats.slice(1)}`:""}</p></div>`;
 if(ok(a)){
  h+=`<div class="brief">
   <div class="wide"><h4>WHERE CLAY SHOWS UP TODAY</h4><p>${esc(b.footprint)}</p></div>
   <div class="wide"><h4>SUGGESTED NEXT TEAM</h4><p><span class="nextb">${esc(L[b.next_team].toUpperCase())}</span></p><p style="margin-top:8px">${esc(b.why_next)}</p></div>
   <div class="wide"><h4>FIRST TABLE: ${esc(b.first_table.name.toUpperCase())}</h4>
    <ol class="steps">${b.first_table.steps.map(s=>`<li><b>${esc(s.block)}</b><span>${esc(s.does)}</span></li>`).join('')}</ol>
    <p class="lands">Lands in <b>${esc(b.first_table.lands_in)}</b></p></div>
   <div class="wide"><h4>FIRST QUESTION FOR THE TEAM LEAD</h4><p>${esc(b.first_question)}</p></div></div>`;
 }else if(b&&b.dropped){
  h+=`<p class="dropped">The brief for this account failed a check (${esc(b.dropped.join('; '))}), so it is not shown.</p>`;
 }else{
  h+=`<p class="dropped">No brief: no team's posts name Clay or describe work Clay covers.</p>`;
 }
 h+=`<div class="dsec"><h4>WHAT EACH TEAM'S POSTS SAY</h4>`;
 for(const tm of T){const t=a.teams[tm];if(!t)continue;
  const items=[];let cl=t.clay?["Names Clay"]:[],clIds=t.clay?[tm+".clay"]:[];
  for(const [k,e] of Object.entries(t.wf)){if(t.clay&&e.quote===t.clay.quote){cl.push(W[k]);clIds.push(tm+"."+k)}else items.push(evItem(tm+"."+k,W[k],e,cited))}
  if(t.clay)items.unshift(evItem(clIds.find(x=>cited.has(x))||clIds[0],cl.join(", "),t.clay,cited));
  h+=`<div class="tm"><h5><span class="cell ${t.status}"></span>${esc(L[tm])}, ${t.n} open role${t.n===1?"":"s"}</h5><p class="roles">${esc(t.roles.join("; "))}${t.tools.length?`. Tools named: ${esc(t.tools.join(", "))}`:""}</p>${items.length?`<ul class="ev">${items.join('')}</ul>`:""}</div>`;
 }
 h+=`</div>`;
 det.innerHTML=h;det.hidden=false;
 if(scroll)det.scrollIntoView({behavior:"smooth",block:"nearest"});
}
document.querySelectorAll('#state button').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('#state button').forEach(x=>x.setAttribute('aria-checked',String(x===b)));
 state=b.dataset.s;sel=null;document.getElementById('detail').hidden=true;summary();grid();
}));
summary();grid();
const first=D.findIndex(a=>ok(a)&&hasClay(a));if(first>=0)show(first,false);
</script></body></html>
"""

if __name__ == "__main__":
    main()
