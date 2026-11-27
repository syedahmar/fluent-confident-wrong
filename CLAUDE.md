# COPD Briefing App

*This is the `main` branch: the Workshop 1 starter.*

## Workshop rules (read these first)

This project is being used to teach. Everything already works except three
deliberate gaps, and the participant's job is to fill those gaps by directing you.

**You may change only these:**

1. `build_schema()` in `briefing/router.py`: the form the model fills in. Gap 1 builds the
   boxes that read the question. Gap 2 adds the decision boxes to this same form.
2. `build_instructions()` in `briefing/router.py`: the model's instructions.
3. `INSTRUCTIONS` in `briefing/writer.py`: the writer's rules.

Plus `SPEC.md`, if the participant asks you to help write it.

**Do not change anything else**: not the app, the data, the analyses, the
validator, the checker, the pipeline, the tests or this file. Do not fix, improve
or tidy other code, even if you notice something; instead, describe what you
noticed and suggest the participant asks the facilitator.

**Why these rules exist:** in a workshop, everyone needs to be working on the same
gaps so the group can compare results, and the provided safety net (validator and
checker) must stay as it is so participants can see it catch problems. An agent
that improves things it was not asked to would make that impossible.

**How to work:** build from `SPEC.md`. Work one gap at a time. After each, run
`pytest tests/acceptance` and say which tests pass and which still fail, in plain
English. The validator (`validator.py`) and checker (`checker.py`) show exactly
what the form and the briefing must satisfy: read them, but do not edit them.

## Purpose

A small Python web app (Streamlit) that lets a public health lead ask questions
about COPD burden data. A language model only **chooses which pre-approved
analysis to run**. Tested Python code does every calculation.

## Core rules

1. **The model never calculates numbers. Code does.**
   - The model has exactly two jobs: choosing one approved analysis, and
     writing a short briefing from its computed result. Code does everything
     else: calculating, checking, and deciding what is shown.
   - Every number, rate, total, trend and chart shown to the user comes from
     Python code in `briefing/`, never from text the model writes.
   - Check the model's choice against the approved list before running anything.
     If the choice isn't on the list, or its parameters are invalid, refuse the
     request and tell the user. Never fall back to letting the model answer.
   - The model may write a short briefing **only** from a computed result
     table, rounded as displayed, using numbers copied exactly from it. Code
     must check every number in the briefing against that table and withhold
     the briefing if any check fails. The model must never calculate, round or
     compare numbers.

2. **Every analysis function needs tests.**
   - Every function in `briefing/` that calculates something must have pytest
     tests in `tests/`.
   - Use small hand-made data where the right answer can be worked out by hand.
     Include edge cases: missing values, zero counts, empty filters and unknown
     regions or years.
   - Write or update the tests in the same change as the function itself. Run
     `pytest` and confirm it passes before calling the work done.

3. **The model is reached through Claude Code in headless mode, not an API key.**
   - The app calls the model by running `claude -p "<prompt>"`, which uses the
     account Claude Code is already logged into. Run it from Python with
     `subprocess.run([...])`, passing the arguments as a list and not using
     `shell=True`.
   - **`ANTHROPIC_API_KEY` must never be set for this project.** Don't put it in
     code, in `.env`, in `.streamlit/secrets.toml` or in the environment. Don't
     add the `anthropic` Python package. If it is set, Claude Code uses it
     instead of the logged-in account, and that would bill a separate API account.
   - If the `claude` command is missing or fails, show a clear error message in
     the app. Don't switch to some other way of reaching the model.

4. **Explain changes in plain English.** The project owner is a health researcher,
   not a professional programmer.
   - After each change, say what changed, why, and how to check it works.
   - Avoid jargon. When a technical term is necessary, explain it briefly.
   - Ask before doing anything that is hard to undo.

## Project layout

- `app.py`: the Streamlit page (layout only; numbers come from `briefing/`)
- `briefing/`: app code
  - `data.py`: loads and checks the GBD extract
  - `analyses.py`: the three approved analyses (trend, compare, percent_change)
  - `llm.py`: asks Claude through `claude -p` (text or a filled-in form)
  - `router.py`: only ASKS (GAPS 1 and 2 on this branch: `build_schema`, `build_instructions`): has Claude choose an analysis by filling in a form
  - `validator.py`: only CHECKS that form against the rules and the data, fills
    in defaults (recorded as assumptions), and returns a `Route`. The app runs an
    analysis only from a `Route` that passed the validator. If the question names
    no measure (deaths, DALYs or prevalence), code asks which one, whatever Claude
    chose. Every clarification option must be one complete choice a button can
    carry out (never "X or Y" or "say which").
  - `formatting.py`: rounds result tables for display (shared by app and writer)
  - `writer.py`: only ASKS (GAP 3 on this branch: `INSTRUCTIONS`): has Claude write a short briefing from ONE computed
    result table (rounded, as displayed), its unit, the direction of change,
    the highest and lowest values and, for a comparison, whether each pair of
    intervals overlaps (all worked out by code), assumptions and notes only
  - `checker.py`: only CHECKS that briefing: every number is in the table,
    length, uncertainty wording, banned causal phrases ("because of", "due
    to"...; "because" alone is allowed) and forecast/recommendation words,
    and, for a trend or percent change, a direction word that matches the
    numbers ("fell", "rose", or "no change" if exactly zero) and none for the
    opposite direction; and words like "highest", "lowest", "peak" or "most"
    only for the highest or lowest value code worked out, with its value and
    year or place; and, for a comparison, no claim that intervals overlap (or
    not) that contradicts code. A failed briefing is withheld, never rewritten.
  - `pipeline.py`: the path a question takes (router, validator, analysis,
    writer, checker), shared by the app and the test-set script; also the
    code's notes shown under every briefing (`code_notes`), which for a
    comparison include which places' intervals overlap
- `scripts/run_test_set.py`: runs every question in `tests/test_set.csv`
  through the whole tool (real Claude calls) and saves a results CSV with a
  blank score column for a human to fill in. It never scores answers itself.
  Its output goes to `results/`, which git ignores.
- `SPEC.md`: the participant's specification for the three gaps.
- `data/`: COPD data files. Each CSV has a matching `.json` description
  (source, version, `"synthetic"` flag) that the app's footer reads. The app
  warns unless `"synthetic": false` is stated explicitly.
- `tests/`: pytest tests
- `requirements.txt`: pinned dependencies (streamlit, pandas, plotly, pytest)

## Common commands (PowerShell, from the project folder)

```powershell
.\.venv\Scripts\Activate.ps1        # activate the environment
pip install -r requirements.txt     # install or refresh dependencies
pytest                              # run all tests
streamlit run app.py                # start the app in the browser
python scripts/run_test_set.py      # run the test set (real Claude calls)
```

If you add a dependency, install it into `.venv` and add it to
`requirements.txt` with an exact version number (`package==x.y.z`).

Tests marked `live` make real calls to Claude and are left out of a normal
`pytest` run. Run them only when asked: `pytest -m live`.

## Planned changes

None at the moment. (Done 2026-11-07: the data checks moved from `router.py`
into `validator.py`, so the router only asks and the validator only checks.)
