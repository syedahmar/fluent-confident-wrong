# COPD Briefing App

## Purpose

A small Python web app (Streamlit) that lets a public health lead ask questions
about COPD burden data. A language model only **chooses which pre-approved
analysis to run**. Tested Python code does every calculation.

## Core rules

1. **The model never calculates numbers. Code does.**
   - The model's only job is to pick one analysis from a fixed list of approved
     analyses, along with its parameters, such as a region or year.
   - Every number, rate, total, trend and chart shown to the user comes from
     Python code in `briefing/`, never from text the model writes.
   - Check the model's choice against the approved list before running anything.
     If the choice isn't on the list, or its parameters are invalid, refuse the
     request and tell the user. Never fall back to letting the model answer.
   - Never ask the model to summarise, round, compare or restate numbers in its
     own words.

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
  - `router.py`: has Claude choose an analysis by filling in a form, then checks it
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
```

If you add a dependency, install it into `.venv` and add it to
`requirements.txt` with an exact version number (`package==x.y.z`).

Tests marked `live` make real calls to Claude and are left out of a normal
`pytest` run. Run them only when asked: `pytest -m live`.

## Planned changes

- **Move the data checks from `router.py` into a new `validator.py`**
  (requested 2026-11-07; do this at the validator stage, before adding any
  new checks). Afterwards **the router only asks the model and the validator
  only checks.**
  - Stays in `router.py`: `route()`, `build_schema()`, `build_instructions()`.
  - Moves to `validator.py`: `check_form()`, `_check_parameters()`,
    `_check_no_invented_numbers()` (form consistency, values in the data, year
    order, defaults filled and recorded, invented-number rejection), with
    their tests from `tests/test_router.py`.
  - Keep behaviour identical and all tests passing throughout the move.
