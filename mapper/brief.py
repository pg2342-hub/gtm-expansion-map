"""One Claude pass per account, in a single Message Batch with a cached system prompt.

Claude reads only what the map found for one company: its one-line description, each GTM team's
open roles and tools, and the quoted job-post sentences. It picks the team to bring in next and
drafts the first Clay table for that team. Code then checks every brief; a brief that fails a
check is dropped, not repaired.
"""

from __future__ import annotations

import json
import re
import time

from mapper.teams import TEAM_LABEL, TEAMS, TOOLS

MODEL = "claude-opus-5-5"

BLOCKS = ["Audiences", "Data marketplace", "Waterfall enrichment", "Signals and intent", "Claygent",
          "Account agents", "Inbound SDR agent", "Workflows", "Functions", "Sequencer", "Ads"]

SYSTEM = f"""You help an enterprise growth strategist plan where a GTM data platform should spread next inside one customer account.

The platform is Clay. Its public building blocks are: {", ".join(BLOCKS)}. Teams use it for CRM enrichment, TAM sourcing, territory planning, outbound, automated inbound, ABM, account research, and acting on signals such as job changes or product usage. It writes results back to the CRM and other tools the team already runs.

For one company you get its one-line description and, for each go-to-market team that has open roles, the role titles, the GTM tools its posts name, and evidence items. Each evidence item has an id, the exact sentence from a public job post, the role, and the posting date. An id ending in ".clay" means that post names Clay. Use only that input. Do not add facts about the company from memory: no customers, funding, headcount, tools or products that are not in the input. Do not claim more than a quote says, do not say a tool the company uses falls short or leaves gaps, and do not call a fit "direct" or "exact". A team hiring for a workflow does not prove it lacks a tool for it, so say what the posts show, not what the company is missing.

Return:
- footprint: one plain sentence on where Clay shows up in the posts today, naming the team, or saying no open post names it. At most 30 words.
- next_team: the team to bring in next. Each team is marked "describes data or tooling work" or "hiring only". Pick a team marked "describes data or tooling work" whose posts do not already name Clay; only if there is none, pick the team whose quotes come closest. Prefer the team whose quoted work Clay covers most clearly.
- why_next: one or two plain sentences on why that team, citing what its posts say. At most 45 words. No hype words, no exclamation marks.
- first_table: the first table that team would run.
  - name: a plain name, at most 8 words.
  - steps: 3 to 5 steps in order. Each has a block from the list and what it does for this team, at most 18 words.
  - lands_in: where the output goes, using only tools named in the input or a plain description such as "the team's CRM". At most 12 words.
- first_question: one question for that team's leader on a first call that would show whether the table is worth building. At most 28 words.
- evidence_ids: the ids you relied on, at least one from next_team.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "footprint": {"type": "string"},
        "next_team": {"type": "string", "enum": TEAMS},
        "why_next": {"type": "string"},
        "first_table": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "steps": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"block": {"type": "string", "enum": BLOCKS}, "does": {"type": "string"}},
                    "required": ["block", "does"], "additionalProperties": False}},
                "lands_in": {"type": "string"},
            },
            "required": ["name", "steps", "lands_in"],
            "additionalProperties": False,
        },
        "first_question": {"type": "string"},
        "evidence_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["footprint", "next_team", "why_next", "first_table", "first_question", "evidence_ids"],
    "additionalProperties": False,
}

COMMON_WORD_TOOLS = {"Segment", "Outreach", "Census", "Unify", "Instantly", "Apollo", "Pylon"}

LIMITS = {"footprint": 34, "why_next": 50, "first_question": 32}


def prompt_for(acct: dict) -> tuple[str, set[str]]:
    lines = [f"Company: {acct['name']}", f"Description: {acct.get('note') or 'not given'}", ""]
    ids = set()
    for team in TEAMS:
        t = acct["teams"].get(team)
        if not t:
            continue
        titles = sorted({r["title"] for r in t["roles"]})
        mark = {"clay": "a post names Clay", "fit": "describes data or tooling work", "hiring": "hiring only"}[t["status"]]
        lines.append(f"Team: {team} ({TEAM_LABEL[team]}), {len(t['roles'])} open roles, {mark}")
        lines.append("Roles: " + "; ".join(titles[:10]) + (" and more" if len(titles) > 10 else ""))
        lines.append("Tools named in its posts: " + (", ".join(t["tools"]) or "none"))
        items = ([("clay", t["clay"])] if t["clay"] else []) + list(t["workflows"].items())
        for k, ev in items:
            eid = f"{team}.{k}"
            ids.add(eid)
            lines.append(f"[{eid}] \"{ev['quote']}\" (role: {ev['role']}; posted {ev['posted'] or 'date not shown'})")
        lines.append("")
    return "\n".join(lines).strip(), ids


def _words(s: str) -> int:
    return len(str(s).split())


def check(brief: dict, prompt: str, ids: set[str], acct: dict) -> list[str]:
    problems = []
    cited = set(brief.get("evidence_ids") or [])
    team = brief.get("next_team")
    if not cited:
        problems.append("cites no evidence")
    if cited - ids:
        problems.append(f"cites unknown evidence {sorted(cited - ids)}")
    if not any(c.startswith(f"{team}.") for c in cited):
        problems.append("cites nothing from the team it picks")
    t = acct["teams"].get(team)
    if not t:
        problems.append(f"picks {team}, which has no open roles")
    else:
        fits = [k for k, x in acct["teams"].items() if x["status"] == "fit"]
        if fits and team not in fits:
            problems.append(f"picks {team} ({t['status']}) while {', '.join(fits)} describe data or tooling work")
    table = brief.get("first_table") or {}
    steps = table.get("steps") or []
    if not 3 <= len(steps) <= 5:
        problems.append(f"table has {len(steps)} steps")
    out_parts = [brief.get("footprint", ""), brief.get("why_next", ""), brief.get("first_question", ""),
                 table.get("name", ""), table.get("lands_in", "")] + [s.get("does", "") for s in steps]
    out_text = ". ".join(map(str, out_parts))
    for num in re.findall(r"\d[\d,.]*", out_text):
        if num.strip(".,") not in prompt:
            problems.append(f"number {num} not in input")
    for tool in TOOLS:
        if tool in prompt:
            continue
        for m in re.finditer(rf"(?<![\w-]){re.escape(tool)}(?![\w-])", out_text):
            # Tools that are also English words ("Segment accounts...") count only mid-sentence.
            start = out_text[:m.start()].rstrip()
            if tool in COMMON_WORD_TOOLS and (not start or start[-1] in ".:;!?"):
                continue
            problems.append(f"names {tool}, which is not in the input")
            break
    for k, limit in LIMITS.items():
        if _words(brief.get(k, "")) > limit:
            problems.append(f"{k} too long")
    if _words(table.get("name", "")) > 10 or _words(table.get("lands_in", "")) > 14:
        problems.append("table name or destination too long")
    if any(_words(s.get("does", "")) > 22 for s in steps):
        problems.append("a table step is too long")
    return problems


def run_batch(accounts: list[dict], client=None, poll: int = 20) -> dict:
    """Returns {name: brief or {"dropped": [...]}}; usage totals under '_usage'."""
    import anthropic
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    client = client or anthropic.Anthropic()
    prompts, reqs = {}, []
    for i, a in enumerate(accounts):
        p, ids = prompt_for(a)
        cid = f"acct-{i}"
        prompts[cid] = (a, p, ids)
        reqs.append(Request(custom_id=cid, params=MessageCreateParamsNonStreaming(
            model=MODEL, max_tokens=4000,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": p}],
        )))
    batch = client.messages.batches.create(requests=reqs)
    while client.messages.batches.retrieve(batch.id).processing_status != "ended":
        time.sleep(poll)
    out, usage = {}, {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    for r in client.messages.batches.results(batch.id):
        a, p, ids = prompts[r.custom_id]
        name = a["name"]
        if r.result.type != "succeeded":
            out[name] = {"dropped": [f"batch result {r.result.type}"]}
            continue
        msg = r.result.message
        u = msg.usage
        usage["input"] += u.input_tokens
        usage["output"] += u.output_tokens
        usage["cache_read"] += u.cache_read_input_tokens or 0
        usage["cache_write"] += u.cache_creation_input_tokens or 0
        if msg.stop_reason == "refusal":
            out[name] = {"dropped": ["refusal"]}
            continue
        text = next((b.text for b in msg.content if b.type == "text"), "")
        try:
            brief = json.loads(text)
        except json.JSONDecodeError:
            out[name] = {"dropped": ["invalid JSON"]}
            continue
        probs = check(brief, p, ids, a)
        out[name] = {"dropped": probs, "raw": brief} if probs else brief
    # Batch price is half the list price ($4 in / $20 out per million on claude-opus-5-5).
    cost = (usage["input"] * 4 + usage["output"] * 20 + usage["cache_read"] * 0.2 + usage["cache_write"] * 5) / 1e6 / 2
    out["_usage"] = {**usage, "dropped": sorted(n for n, b in out.items() if isinstance(b, dict) and b.get("dropped")), "batch_id": batch.id, "cost_usd": round(cost, 4), "model": MODEL}
    return out
