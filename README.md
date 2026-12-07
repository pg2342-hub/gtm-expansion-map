# GTM expansion map

Reads the open job posts of fast-growing software companies, sorts them into go-to-market teams, and shows which teams' posts already name Clay and which are hiring for work Clay covers without naming it. For each account, Claude picks the team to bring in next and drafts that team's first Clay table, citing the job-post sentences it used. Code checks every brief before it is shown.

Demo: https://pranavgudise.dev/gtm-expansion-map/

## What it does

1. **Find the board** (`mapper/sources.py`): public Ashby, Greenhouse and Lever APIs. A guessed board only counts if it carries the company's name or domain. Accounts are in `config/accounts.csv`.
2. **Read by code** (`mapper/teams.py`): keeps sales, GTM ops, marketing, customer success and partnerships roles; flags posts that name Clay as the product (not a person called Clay); finds the workflows Clay's own site lists (CRM enrichment, inbound scoring and routing, signals, outbound, TAM and ABM, expansion and renewals, account research, GTM automation) and keeps the first sentence for each, with role, date and link; lists the GTM tools each team names.
3. **Brief** (`mapper/brief.py`): one Message Batch on Claude Opus 5.5 with a cached system prompt. For each account with a Clay mention or Clay-covered work, Claude writes where Clay shows up today, the team to bring in next and why, a 3 to 5 step first table built from Clay's public building blocks, and a first question for that team's lead.
4. **Check by code**: every cited quote must exist and one must come from the picked team; the picked team must have open roles and must not already name Clay while another team's posts could; every number and every GTM tool named must appear in the input; fields stay inside word limits. A brief that fails is dropped, not repaired. A brief is reused until its input changes.
5. **Page** (`scripts/build_demo.py`): builds `docs/index.html` from `data/map.json`.

A post that names Clay shows a team uses it. A team hiring for the work without naming it may use another tool or nothing yet, so the map treats it as a question to ask, not a gap.

## Run it

```
pip install -r requirements.txt
python -m mapper.run --no-brief                     # boards and reading, no key needed
ANTHROPIC_API_KEY=... python -m mapper.run          # adds the briefs
python scripts/build_demo.py
pytest -q
```

The `map` workflow runs the same steps in GitHub Actions and publishes the page.
