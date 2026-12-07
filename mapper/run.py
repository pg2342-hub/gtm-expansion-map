"""Run the map: find boards, read posts, brief, write data/map.json.

    python -m mapper.run                # full run (needs network; brief step needs ANTHROPIC_API_KEY)
    python -m mapper.run --no-brief     # everything except the Claude pass
    python -m mapper.run --only Ramp,Notion
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mapper import sources, teams

OUT = Path("data/map.json")


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def accounts() -> list[dict]:
    return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(open("config/accounts.csv"))]


def collect(c: dict) -> dict:
    board = sources.find_board(c)
    if not board:
        return {**c, "board": None}
    read = teams.read_jobs(board["jobs"])
    return {**c, "board": {"ats": board["ats"], "slug": board["slug"]}, **read}


def evidence_key(a: dict) -> str:
    from mapper.brief import SYSTEM, prompt_for
    p, _ = prompt_for(a)
    return hashlib.sha256((p + SYSTEM).encode()).hexdigest()[:12]


def briefable(a: dict) -> bool:
    return any(t["status"] in ("clay", "fit") for t in a.get("teams", {}).values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-brief", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()

    t0 = time.time()
    uni = accounts()
    with ThreadPoolExecutor(max_workers=10) as pool:
        accts = list(pool.map(collect, uni))
    with_board = [a for a in accts if a.get("board")]

    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    briefs, usage = {}, old.get("brief_usage")
    runs = old.get("brief_runs") or ([usage] if usage else [])
    # A brief is kept until its input (or the prompt) changes, so a rerun only pays for changed accounts.
    for a in old.get("accounts", []):
        if a.get("brief") and not a["brief"].get("dropped") and a.get("evidence_key"):
            briefs[a["name"]] = (a["evidence_key"], a["brief"])
    for a in with_board:
        a["evidence_key"] = evidence_key(a)
    only = {norm(x) for x in args.only.split(",") if x.strip()}
    todo = [a for a in with_board if briefable(a)
            and (not only or norm(a["name"]) in only)
            and briefs.get(a["name"], ("", None))[0] != a["evidence_key"]]
    fresh = {}
    if not args.no_brief and todo:
        from mapper.brief import run_batch
        fresh = run_batch(todo)
        usage = {**fresh.pop("_usage"), "briefs_written": len(todo), "run_date": time.strftime("%Y-%m-%d")}
        runs = runs + [usage]

    for a in with_board:
        if a["name"] in fresh:
            a["brief"] = fresh[a["name"]]
        elif briefable(a) and briefs.get(a["name"], ("", None))[0] == a["evidence_key"]:
            a["brief"] = briefs[a["name"]][1]
        else:
            a["brief"] = None

    def n_status(s):
        return sum(1 for a in with_board if any(t["status"] == s for t in a["teams"].values()))

    team_counts = {tm: {s: sum(1 for a in with_board if a["teams"].get(tm, {}).get("status") == s)
                        for s in ("clay", "fit", "hiring")} for tm in teams.TEAMS}
    result = {
        "generated": time.strftime("%Y-%m-%d"),
        "counts": {
            "accounts_checked": len(uni),
            "with_public_job_board": len(with_board),
            "without_board": sorted(a["name"] for a in accts if not a.get("board")),
            "gtm_roles": sum(a["gtm_roles"] for a in with_board),
            "open_roles": sum(a["open_roles"] for a in with_board),
            "name_clay": n_status("clay"),
            "with_fit_team": n_status("fit"),
            "briefed": sum(1 for a in with_board if a.get("brief") and not a["brief"].get("dropped")),
            "briefs_dropped": sum(1 for a in with_board if a.get("brief") and a["brief"].get("dropped")),
            "by_team": team_counts,
        },
        "brief_usage": usage,
        "brief_runs": runs,
        "accounts": sorted(with_board, key=lambda a: a["name"].lower()),
        "runtime_s": round(time.time() - t0),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1))
    print(json.dumps({k: v for k, v in result["counts"].items() if k != "by_team"}), "usage:", usage)


if __name__ == "__main__":
    main()
