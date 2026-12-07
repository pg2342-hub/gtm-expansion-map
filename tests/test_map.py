from mapper.brief import check, prompt_for
from mapper.teams import names_clay, read_jobs, team_of


def test_team_of():
    assert team_of("Revenue Operations Manager") == "gtm_ops"
    assert team_of("GTM Engineer") == "gtm_ops"
    assert team_of("Account Executive, Mid-Market") == "sales"
    assert team_of("Solutions Engineer") == "sales"
    assert team_of("Customer Success Manager, Enterprise") == "cs"
    assert team_of("Senior Manager, Demand Generation") == "marketing"
    assert team_of("Partner Manager, Alliances") == "partnerships"
    assert team_of("Software Engineer, Growth") is None
    assert team_of("Product Manager, Growth") is None
    assert team_of("Forward Deployed Engineer") is None
    assert team_of("Recruiter, GTM") is None
    assert team_of("Senior People Business Partner") is None
    assert team_of("IT Support / Operations Engineer") is None


def test_names_clay():
    assert names_clay("Experience with tools like Clay, Apollo and Salesforce is a plus.")
    assert names_clay("You will build workflows in Clay to enrich our CRM.")
    assert names_clay("Familiar with clay.com tables.")
    assert not names_clay("Report to Clay Johnson, our VP of Sales.")
    assert not names_clay("We sculpt with clay on Fridays.")
    assert not names_clay("Claymore is our office dog.")
    assert not names_clay("Clay spent 18 years at Google, where he most recently led Google Labs.")
    assert not names_clay("Baseten powers inference for AI companies, like Cursor, Notion, Clay, and Gamma.")
    assert names_clay("Our GTM tech stack includes tools like Salesforce, Amplemarket, Clay, and Equals.")


JOBS = [
    {"title": "Revenue Operations Manager", "url": "u1", "posted": "2026-11-20",
     "text": "You will own our Salesforce instance. Build enrichment workflows in Clay to keep account data clean."},
    {"title": "Customer Success Manager", "url": "u2", "posted": "2026-11-25",
     "text": "Drive expansion and renewals across a book of enterprise accounts. Use product usage signals to spot churn risk early."},
    {"title": "Software Engineer", "url": "u3", "posted": "2026-11-01", "text": "Write code. Enrich data pipelines."},
]


def test_read_jobs():
    r = read_jobs(JOBS)
    assert r["gtm_roles"] == 2 and r["open_roles"] == 3
    assert r["teams"]["gtm_ops"]["status"] == "clay"
    assert "Salesforce" in r["teams"]["gtm_ops"]["tools"]
    cs = r["teams"]["cs"]
    assert cs["status"] == "fit" and "expansion" in cs["workflows"] and "signals" in cs["workflows"]
    assert "sales" not in r["teams"]


def _acct():
    return {"name": "Example", "note": "software", **read_jobs(JOBS)}


def _brief(**kw):
    b = {"footprint": "The revenue operations post names Clay for enrichment.",
         "next_team": "cs", "why_next": "Its customer success posts ask for expansion and renewals driven by usage signals.",
         "first_table": {"name": "Expansion signals by account", "lands_in": "Salesforce account record",
                         "steps": [{"block": "Signals and intent", "does": "Watch product usage for each account."},
                                   {"block": "Waterfall enrichment", "does": "Add new buyers in teams that are not users yet."},
                                   {"block": "Claygent", "does": "Summarize each account's expansion case for the CSM."}]},
         "first_question": "Which usage change tells your team an account is ready to expand?",
         "evidence_ids": ["cs.expansion", "cs.signals"]}
    b.update(kw)
    return b


def test_check_passes_good_brief():
    a = _acct()
    p, ids = prompt_for(a)
    assert check(_brief(), p, ids, a) == []


def test_check_catches_problems():
    a = _acct()
    p, ids = prompt_for(a)
    assert any("unknown evidence" in x for x in check(_brief(evidence_ids=["cs.made_up"]), p, ids, a))
    assert any("describe data or tooling work" in x for x in check(_brief(next_team="gtm_ops", evidence_ids=["gtm_ops.clay"]), p, ids, a))
    assert any("no open roles" in x for x in check(_brief(next_team="marketing", evidence_ids=["cs.expansion"]), p, ids, a))
    bad = _brief(why_next="They grew 40% last year according to HubSpot data.")
    probs = check(bad, p, ids, a)
    assert any("number 40" in x for x in probs) and any("HubSpot" in x for x in probs)


def test_common_word_tool_at_sentence_start():
    a = _acct()
    p, ids = prompt_for(a)
    b = _brief()
    b["first_table"]["steps"][0]["does"] = "Segment accounts by usage tier."
    assert check(b, p, ids, a) == []
    b["first_table"]["steps"][0]["does"] = "Pull events from Segment for each account."
    assert any("Segment" in x for x in check(b, p, ids, a))
