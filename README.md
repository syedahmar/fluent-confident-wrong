# COPD briefing tool · Workshop 1: Fluent, Confident, Wrong

*A guided first step into responsible AI development for healthcare: build a working tool in an
afternoon, and learn the design patterns that make it trustworthy.*

A small web app that lets a public health lead ask
plain-language questions about COPD burden. A language model has exactly two jobs:
choosing one approved analysis, and writing a short briefing from its computed result.
Tested Python code does everything else: calculating, checking, and deciding what is shown.

This code was built in Workshop 0 with Claude Code, then packaged for teaching.

## What you need

- A **Claude Pro subscription** (or higher). It is the only cost: Claude Code builds the
  app, and the app reaches the model through Claude Code too (`claude -p`), so there is
  no API key.
- A free **IHME account**, to download the data yourself (Step 0 below). The data file is
  not in this repository, because IHME's terms restrict passing it on.
- Your own laptop (Windows or macOS) with **Python 3.11+** and the terminal version of
  **Claude Code**. The workshop runs locally: download this repository to a folder on your
  computer (green **Code** button, then **Download ZIP**, or `git clone`).
- **Never set `ANTHROPIC_API_KEY`** for this project: if it is set, Claude Code bills a
  separate API account instead of using your subscription.

## Two versions (branches)

| Branch | What it is |
| --- | --- |
| `main` | The workshop starter. Everything works except three deliberate gaps, the model's two jobs: the router's form and instructions, and the writer's rules. You fill them in during the Build beat. |
| `complete` | The finished tool. The facilitator's fallback, and the answer to compare with afterwards. |

Switch with `git checkout complete` and back with `git checkout main`. You can also read
the finished tool on GitHub: https://github.com/syedahmar/fluent-confident-wrong/tree/complete

## Step 0: get the data

The tool needs one file, `data/gbd_copd_v1.csv`, which you download from IHME yourself.
Getting real data under a licence is part of real work, so we do it properly. Follow
`data/README.md`: register, accept IHME's non-commercial agreement, make the listed
selections, download, rename the file and check it. Nothing else will work until this is done.

## Getting started

Open a terminal in the project folder.

**Windows (PowerShell). The workshop was tested on Windows.**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
claude                            # once, to log in with your Pro account; then /exit
streamlit run app.py
```

**macOS (Terminal). These commands are provided but have not been tested by the author.**
If one fails, tell the facilitator what you saw; that helps everyone.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
claude                            # once, to log in with your Pro account; then /exit
streamlit run app.py
```

Keep Claude Code in one terminal and the running app in another. **After Claude Code
changes code, stop the app (Ctrl+C) and start it again** before testing.

## Tests

```
pytest                     # everything (no real Claude calls)
pytest tests/acceptance    # the tests for the three gaps: they pass once you have built them
pytest -m live             # a few real calls to Claude through your subscription
python scripts/run_test_set.py   # the 26-question test set; results go to results/
python scripts/summarise_scores.py results/<your file>.csv   # after filling in "score"
```

On `main`, `pytest` reports the acceptance tests as failing until the gaps are filled.
That is expected. Without the data file, tests that use the real data stop with a message
asking for it: do Step 0 first.

## Layout

```
app.py                 the web page (layout only)
briefing/data.py       loads and checks the GBD extract
briefing/analyses.py   the three approved analyses: trend, compare, percent_change
briefing/llm.py        asks Claude through claude -p (text, or a filled-in form)
briefing/router.py     ASKS: Claude fills in a form choosing one analysis     (gaps 1 and 2 on main)
briefing/validator.py  CHECKS the form against the rules and the data
briefing/writer.py     ASKS: Claude writes a briefing from one computed result (gap 3 on main)
briefing/checker.py    CHECKS every number and claim in the briefing
briefing/pipeline.py   the path a question takes, shared by the app and the test-set script
tests/test_set.csv     26 questions (suite W1-EVAL-2.1): 10 standard, 10 challenge, 6 matched
scripts/run_test_set.py     runs the 26 questions; you score the "score" column afterwards
scripts/summarise_scores.py counts the scores and gives the pass rate
CLAUDE.md              standing instructions Claude Code reads every session
SPEC.md                where you write your specification (main only)
```

## Data

The data are from the IHME Global Burden of Disease Study 2023, downloaded by you from the
GBD Results Tool (https://vizhub.healthdata.org/gbd-results/). The file is deliberately not
included here: IHME's free licence is for non-commercial use by registered users and does not
let us redistribute it. See `data/README.md` for exactly what to download, the licence
and the citation. If you work for a commercial organisation, check with IHME before you start.

## Licence

This repository (code, documentation and teaching materials) is licensed under the
**PolyForm Noncommercial License 1.0.0**. You may use, copy and adapt it for any noncommercial
purpose, including personal study, research, and use by educational institutions, charities
and public health organisations, provided you keep the licence terms and the notice in
`NOTICE`. Commercial use, including teaching it as a paid course, needs a separate licence from
the author. This is a source-available licence, not an open-source one. See `LICENSE` and
`NOTICE`.

The licence does not cover IHME data, which is not included and stays under IHME's own terms.
The tool is for teaching: it is not a medical device and its output must not be used for
clinical or policy decisions.
