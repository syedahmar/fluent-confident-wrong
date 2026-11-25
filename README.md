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
- Either your own laptop with **Python 3.11+** and the terminal version of **Claude Code**,
  or a **GitHub Codespace** (everything is installed for you).
- **Never set `ANTHROPIC_API_KEY`** for this project: if it is set, Claude Code bills a
  separate API account instead of using your subscription.

## Two versions (branches)

| Branch | What it is |
| --- | --- |
| `main` | The workshop starter. Everything works except three deliberate gaps, the model's two jobs: the router's form and instructions, and the writer's rules. You fill them in during the Build beat. |
| `complete` | The finished tool. The facilitator's fallback, and the answer to compare with afterwards. |

Switch with `git checkout complete` and back with `git checkout main`.

## Getting started

**On your laptop (Windows PowerShell shown):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
claude                            # once, to log in with your Pro account; then /exit
streamlit run app.py
```

**In a Codespace:** open the repository in a Codespace, wait for setup, type `claude` once
in the terminal to log in, then `streamlit run app.py`.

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
That is expected.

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
tests/test_set.csv     26 questions (suite W1-EVAL-2.0): 10 standard, 10 challenge, 6 matched
scripts/run_test_set.py     runs the 26 questions; you score the "score" column afterwards
scripts/summarise_scores.py counts the scores and gives the pass rate
evaluation/            historical scored runs, reference calculations and facilitator sheet
                       (complete only)
CLAUDE.md              standing instructions Claude Code reads every session
SPEC.md                where you write your specification (main only)
```

## Data

`data/gbd_copd_v1.csv` is an extract from the IHME Global Burden of Disease Study 2023,
from the GBD Results Tool (https://vizhub.healthdata.org/gbd-results/). See
`data/README.md` and `data/citation.txt` for the selections and the citation.
IHME data is free for non-commercial use with attribution: check IHME's current terms
before sharing this repository or the data publicly.
