"""Read one company's open job posts into a map of go-to-market teams. Code only, no model.

For each team it keeps the open roles, the GTM data tools the posts name, whether any post
names Clay (with the sentence), and the workflows Clay covers that the posts describe (each
with the exact sentence, role, date and link it came from).
"""

from __future__ import annotations

import re

TEAMS = ["sales", "gtm_ops", "marketing", "cs", "partnerships"]
TEAM_LABEL = {"sales": "Sales", "gtm_ops": "GTM ops", "marketing": "Marketing",
              "cs": "Customer success", "partnerships": "Partnerships"}

# Order matters: the first team whose pattern matches the title wins.
_TEAM_RX = [
    ("gtm_ops", r"rev(enue)?\s*op|sales\s*op|marketing\s*op|\bgtm\b.*\b(op|operations|engineer|systems|strategy)|"
                r"go[- ]to[- ]market\b.*\b(op|operations|engineer|systems|strategy)|business systems|sales systems|"
                r"\bcrm\b|deal desk|growth engineer|revenue strategy|sales strategy|marketing (technology|systems)|"
                r"revenue (systems|analyst|analytics)|sales analyst|growth analyst|marketing analyst|business operations|\bbizops\b"),
    ("partnerships", r"partner|alliance|channel"),
    ("cs", r"customer success|account manag|customer experience|\bcx\b|support|renewal|implementation|onboarding|"
           r"customer (operations|engagement)|technical account"),
    ("sales", r"sales|account executive|\bae\b|\bsdr\b|\bbdr\b|business development|solutions? engineer|"
              r"solutions? consultant|enterprise account|commercial|\bcro\b|head of revenue|revenue lead"),
    ("marketing", r"\bmarketing\b|\bmarketer|growth|demand gen|lifecycle|brand|content|community|communications|events|\babm\b|\bseo\b|"
                  r"developer relations|devrel|social media|copywrit"),
]
# Builder and research titles stay out unless the title is clearly a GTM one.
_NOT_GTM = re.compile(r"software engineer|engineer(ing)? manager|developer(?! relations)|scientist|designer|"
                      r"product manager|researcher|\bresearch\b|recruit|counsel|attorney|accountant|payroll|"
                      r"security engineer|data engineer|ml engineer|infrastructure|people (business )?partner|\bhr\b|human resources|"
                      r"it support|\bit (operations|systems)|talent|people operations", re.I)
_GTM_ENGINEERISH = re.compile(r"sales engineer|solutions? engineer|gtm engineer|go[- ]to[- ]market engineer|"
                              r"growth engineer|marketing engineer|forward deployed", re.I)


def team_of(title: str) -> str | None:
    t = title.lower()
    if _NOT_GTM.search(t) and not _GTM_ENGINEERISH.search(t):
        return None
    if "forward deployed" in t:
        return None
    for team, rx in _TEAM_RX:
        if re.search(rx, t):
            return team
    return None


# Workflows Clay's public site lists (CRM enrichment, TAM sourcing, territory planning, outbound,
# automated inbound, ABM, account research, signals and intent), matched in job-post sentences.
WORKFLOWS = {
    "enrichment": ("CRM enrichment and data quality",
                   r"\benrich|data (quality|hygiene|integrity)|clean(ing)? (up )?(our |the )?(crm|data)|dedup|firmographic|"
                   r"(crm|account|contact) data"),
    "inbound": ("Inbound scoring and routing",
                r"lead scor|account scor|lead routing|rout(e|ing) (inbound|leads)|speed[- ]to[- ]lead|inbound (lead|qualification|routing|pipeline)|"
                r"qualif(y|ying|ication) (inbound|leads)|\bMQLs?\b"),
    "signals": ("Signals and intent",
                r"intent (data|signals?)|buying signals?|(champion|contact|buyer)s?'? job changes?|job[- ]change (alerts?|signals?|tracking)|trigger events?|signal[- ]based|website visitors?|"
                r"product[- ]usage signals?|usage signals?"),
    "outbound": ("Outbound and prospecting",
                 r"\boutbound\b|\bprospect(ing|s)?\b|list[- ]build|pipeline generation|generate pipeline|cold (email|outreach|call)|"
                 r"book(ing)? meetings|sequences?\b"),
    "targeting": ("TAM, ICP and ABM",
                  r"\bABM\b|account[- ]based (marketing|plays?|programs?|strategy)|total addressable|ideal customer profile|"
                  r"\bICP (definition|scoring|model|fit|accounts?|lists?)|(define|build|refine|validate|score)\w* (our |the |an |each )?ICP\b|"
                  r"whitespace|white space|territor(y|ies) (planning|design|carving|carve)|account (tiering|segmentation|scoring|prioritization)"),
    "expansion": ("Expansion and renewals",
                  r"\bexpansion\b|upsell|cross[- ]sell|net (revenue|dollar) retention|\bNRR\b|\bNDR\b|\bchurn\b|"
                  r"renewals?|health scor"),
    "research": ("Account research",
                 r"account research|research (target )?(accounts|prospects|companies|buyers)|pre[- ]call research|"
                 r"stakeholder mapping|account intelligence"),
    "automation": ("GTM automation",
                   r"automat(e|ing|ion) (of )?(our )?(gtm|go-to-market|outreach|outbound|prospecting|lead|sales|revenue)\b|"
                   r"(ai|llm) (agents?|workflows?) (for|in|across) (sales|marketing|gtm|go-to-market|revenue)|"
                   r"\bgtm engineer|\bn8n\b|make\.com"),
}
_WF_RX = {k: re.compile(rx, re.I) for k, (_, rx) in WORKFLOWS.items()}

TOOLS = ["Salesforce", "HubSpot", "Apollo", "ZoomInfo", "Gong", "Outreach", "Salesloft", "6sense", "Clearbit",
         "Sales Navigator", "Marketo", "Gainsight", "Snowflake", "dbt", "Census", "Hightouch", "Common Room",
         "Chili Piper", "LeanData", "Clari", "Pylon", "Zendesk", "Intercom", "Segment", "Amplitude", "Looker",
         "Tableau", "Retool", "Zapier", "n8n", "Smartlead", "Instantly", "Unify", "Demandbase", "Bombora"]
_TOOL_RX = {t: re.compile(rf"(?<![\w-]){re.escape(t)}(?![\w-])", 0 if t[0].isupper() else re.I) for t in TOOLS}

# "Clay" as the product: a capitalized whole word, or the domain. A capitalized word right after it
# ("Clay Johnson") reads as a person's name, unless it is a tool or a sentence break.
_CLAY = re.compile(r"(?<![\w@/-])Clay(?![\w-])|clay\.com", 0)
_CLAY_PERSON = re.compile(r"\bClay\s+[A-Z][a-z]+")


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])|\s*[•·●▪]\s*|\n+|\s{2,}|(?<=[a-z])\s*-\s+(?=[A-Z])", text or "")
    out = []
    for p in parts:
        p = re.sub(r"\s+", " ", p).strip(" -*;:")
        if 25 <= len(p) <= 320:
            out.append(p)
    return out


_CLAY_TOOL_CONTEXT = re.compile(r"\b(tools?|stack|workflows?|tables?|enrich\w*|systems?|platforms?|using|in Clay|with Clay|"
                                r"like Clay|such as Clay|experience|familiar\w*|automation)\b", re.I)
_CLAY_NOT_TOOL = re.compile(r"\bcustomers?\b|companies (like|such as)|\bpowers\b|trusted by|used by|backed by|investors?|"
                            r"\bspent\b|\bjoined\b|\bfounder|\bCEO\b", re.I)


def names_clay(sentence: str) -> bool:
    """True when the sentence names Clay as a tool the team uses or wants experience with."""
    if not _CLAY.search(sentence) or _CLAY_NOT_TOOL.search(sentence):
        return False
    for m in _CLAY_PERSON.finditer(sentence):
        nxt = m.group(0).split()[1]
        if nxt not in TOOLS and nxt not in {"And", "Or", "Tables", "Table", "Workflows"}:
            return False
    others = any(rx.search(sentence) for t, rx in _TOOL_RX.items())
    return others or bool(_CLAY_TOOL_CONTEXT.search(sentence))


# Every sales or success post mentions prospecting, territories or renewals. Those alone do not
# make a team a fit; the team has to describe at least one of the data and tooling workflows.
STRONG = {"enrichment", "inbound", "signals", "research", "automation", "targeting"}


def _boilerplate(jobs: list[dict]) -> set[str]:
    """Sentences repeated across many of one company's posts (about-us text, customer lists)."""
    seen: dict[str, int] = {}
    for j in jobs:
        for s in set(_sentences(j["text"])):
            seen[s] = seen.get(s, 0) + 1
    floor = max(3, int(0.3 * len(jobs)))
    return {s for s, n in seen.items() if n >= floor}


def read_jobs(jobs: list[dict]) -> dict:
    teams: dict[str, dict] = {}
    gtm_roles = 0
    skip = _boilerplate(jobs)
    for j in jobs:
        team = team_of(j["title"])
        if not team:
            continue
        gtm_roles += 1
        t = teams.setdefault(team, {"roles": [], "workflows": {}, "clay": None, "tools": []})
        t["roles"].append({"title": j["title"], "url": j["url"], "posted": j.get("posted", "")})
        ev = {"role": j["title"], "url": j["url"], "posted": j.get("posted", "")}
        for s in _sentences(j["text"]):
            if s in skip:
                continue
            if t["clay"] is None and names_clay(s):
                t["clay"] = {"quote": s, **ev}
            for k, rx in _WF_RX.items():
                if k not in t["workflows"] and rx.search(s):
                    t["workflows"][k] = {"quote": s, **ev}
            for tool, rx in _TOOL_RX.items():
                if tool not in t["tools"] and rx.search(s):
                    t["tools"].append(tool)
    for t in teams.values():
        t["status"] = "clay" if t["clay"] else ("fit" if STRONG & set(t["workflows"]) else "hiring")
    return {"teams": teams, "gtm_roles": gtm_roles, "open_roles": len(jobs)}


def evidence(teams: dict) -> dict[str, dict]:
    """Flat {id: evidence} for the brief step, ids like 'cs.expansion' or 'sales.clay'."""
    out = {}
    for team, t in teams.items():
        if t["clay"]:
            out[f"{team}.clay"] = t["clay"]
        for k, e in t["workflows"].items():
            out[f"{team}.{k}"] = e
    return out
