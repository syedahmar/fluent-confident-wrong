"""Run every question in tests/test_set.csv through the whole tool and save the results.

From the project folder, with the environment active:

    python scripts/run_test_set.py
    python scripts/run_test_set.py --input tests/test_set.csv --output results/my_run.csv

Each question goes through exactly the same steps as the app's "Ask a question"
tab (briefing/pipeline.py): Claude chooses, the validator checks, code runs the
analysis, Claude writes a briefing, the checker checks it. This makes real calls
to Claude (up to two per question), so a full run takes a few minutes.

The output CSV has one row per question. The "score" column (and the two columns after
it) are left blank for the human evaluator: this script never judges whether an answer
was right. Score with the codes listed at the top of scripts/summarise_scores.py (C, RR, RC, W, WR,
UC, F), then run that script on the finished file.

A small file next to the output (<name>.meta.json) records the app commit, suite version,
run date and model settings, with "unknown" for anything that cannot be established.

Columns:
  id, type, question, expected, pair   copied from the test set
  suite_version, expected_*            copied from the test set when present (the
                                       structured expected action and parameters)
  outcome            answered    - an approved analysis ran
                     refused     - Claude declined, or its answer failed the checks
                                   (see refused_by)
                     clarify     - Claude asked for one more detail
                     error       - the run failed (Claude could not be reached, or the
                                   app was not ready)
  observed_action    run_analysis, refuse, clarify, or none (nothing usable came back)
  observed_refusal_reason  for a refusal by Claude: the reason code it gave
  refused_by         for refusals: "Claude" (it declined) or "checks" (the
                     validator or the analysis rejected Claude's choice)
  analysis           trend, compare or percent_change
  parameters         the settings the analysis was run with
  assumptions        what was assumed or filled in
  result_table       the computed result, rounded as the app shows it: the unit,
                     then each place and year with its value and 95% interval
  headline           percent change only: the change, as the app's headline
  code_notes         the notes code attached, including (for a comparison) which
                     intervals overlap; shown in the app under the briefing
  briefing_or_message  what the user would see: the briefing, or the refusal,
                     clarification or error message
  briefing_withheld  "yes" if the analysis ran but the checker withheld the briefing
  checker_problem    why the checker withheld the briefing (blank if shown)
  flagged_numbers    numbers in the withheld briefing that are not in the table
  withheld_briefing  DIAGNOSTIC ONLY: the raw text the checker withheld. The user never
                     sees it. Do not score it as the user-facing response.
  validation_problem why the validator rejected Claude's request (blank if it did not)
  execution_error    the error text for a failed run (blank otherwise)
  seconds            how long the question took
  score              blank, for the human evaluator (one of C RR RC W WR UC F)
  failure_characteristics  blank, for the evaluator (short free text)
  evaluator_comments blank, for the evaluator
"""

import argparse
import csv
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))   # so "briefing" can be imported when run as a script

from briefing.data import load                                         # noqa: E402
from briefing.formatting import display_table                          # noqa: E402
from briefing.pipeline import (  # noqa: E402
    REFUSAL_MESSAGES, add_briefing, choose_and_run, code_notes,
)

TEST_SET_COLUMNS = ["id", "type", "question", "expected", "pair"]
OPTIONAL_TEST_SET_COLUMNS = [
    "suite_version", "expected_action", "expected_analysis", "expected_measure",
    "expected_metric", "expected_locations", "expected_start_year", "expected_end_year",
    "expected_year", "expected_refusal_reason", "expected_caveats",
]
RUN_COLUMNS = [
    "outcome", "observed_action", "observed_refusal_reason", "refused_by", "analysis",
    "parameters", "assumptions", "result_table", "headline", "code_notes",
    "briefing_or_message", "briefing_withheld", "checker_problem", "flagged_numbers",
    "withheld_briefing", "validation_problem", "execution_error", "seconds",
    "app_commit", "run_date",
]
SCORE_COLUMNS = ["score", "failure_characteristics", "evaluator_comments"]
OUTPUT_COLUMNS = (TEST_SET_COLUMNS + OPTIONAL_TEST_SET_COLUMNS + RUN_COLUMNS + SCORE_COLUMNS)


def summarise(result, parameters):
    """The result_table, headline and code_notes columns, from the rounded table the
    app shows (display_table), so every number matches the screen. No calculation."""
    shown = display_table(result.table, result.metric)
    headline = ""
    if "Item" in shown:                                            # percent_change
        items = shown.set_index("Item")
        headline = (f"{items.loc['Percent change', 'Value']} from {parameters['start_year']} "
                    f"to {parameters['end_year']} (from {items.loc['Start', 'Value']} to "
                    f"{items.loc['End', 'Value']}; absolute change "
                    f"{items.loc['Absolute change', 'Value']})")
        shown = shown[shown["Item"].isin(["Start", "End"])]    # rows with a year and interval

    parts = []
    for _, row in shown.iterrows():
        place = (f"{row['Rank']}. {row['Location']} {parameters['year']}" if "Rank" in shown
                 else f"{parameters['location']} {row['Year']}")
        parts.append(f"{place}: {row['Value']} "
                     f"(95% UI {row['Lower (95% UI)']} to {row['Upper (95% UI)']})")
    return {"result_table": f"{result.unit}: " + "; ".join(parts),
            "headline": headline,
            "code_notes": " | ".join(code_notes(result))}


def describe(outcome, data):
    """Turn a pipeline outcome into the run columns (everything the run itself fills in)."""
    row = dict.fromkeys(RUN_COLUMNS, "")
    row["observed_action"] = "none"

    if "notice" in outcome:      # the app could not run (for example a gap not built yet)
        row.update(outcome="error", execution_error=outcome["notice"],
                   briefing_or_message=outcome["notice"])
        return row
    if "error" in outcome:
        row.update(outcome="error", execution_error=outcome["error"],
                   briefing_or_message=f"Could not ask Claude. {outcome['error']}")
        return row
    if "rejected" in outcome:
        row.update(outcome="refused", refused_by="checks",
                   validation_problem=outcome["rejected"],
                   briefing_or_message="Refused: Claude's answer did not pass the checks, "
                                       f"so nothing was run. Problem found: {outcome['rejected']}")
        return row

    r = outcome["route"]
    row["observed_action"] = r.action
    row["assumptions"] = " | ".join(r.assumptions)
    if r.action == "run_analysis":
        row.update(outcome="answered", analysis=r.analysis,
                   parameters=json.dumps(r.parameters),
                   **summarise(outcome["result"], r.parameters))
        if "briefing" in outcome:
            row["briefing_or_message"] = outcome["briefing"]
        else:
            problem = outcome.get("briefing_problem", "")
            row["briefing_or_message"] = f"No written briefing this time ({problem})"
            if "withheld_briefing" in outcome:     # the checker withheld a written briefing
                row.update(briefing_withheld="yes", checker_problem=problem,
                           withheld_briefing=outcome["withheld_briefing"],
                           flagged_numbers=", ".join(outcome.get("flagged_numbers", [])))
            else:                                   # no briefing was produced at all
                row["execution_error"] = problem
    elif r.action == "refuse":
        first, last = int(data["year"].min()), int(data["year"].max())
        message = ("Claude declined to run an analysis. "
                   + REFUSAL_MESSAGES[r.refusal_reason].format(first=first, last=last))
        if r.explanation:
            message += f" Claude's note: {r.explanation}"
        row.update(outcome="refused", refused_by="Claude", briefing_or_message=message,
                   observed_refusal_reason=r.refusal_reason or "")
    else:  # clarify
        row.update(outcome="clarify",
                   briefing_or_message=(f"Claude needs one more detail. "
                                        f"{r.clarification_question} Options: "
                                        + " | ".join(r.clarification_options)))
    return row


def _git_commit():
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROJECT, capture_output=True,
                             text=True, timeout=10)
        commit = out.stdout.strip() if out.returncode == 0 else ""
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=PROJECT,
                               capture_output=True, text=True, timeout=10).stdout.strip()
        return (commit + (" (uncommitted changes)" if dirty else "")) if commit else "unknown"
    except Exception:   # also covers the tests' guard against real subprocess calls
        return "unknown"


def _claude_version():
    try:
        out = subprocess.run(["claude", "--version"], capture_output=True, text=True,
                             timeout=20)
        return out.stdout.strip() or "unknown"
    except Exception:   # also covers the tests' guard against real subprocess calls
        return "unknown"


def run_metadata(suite_version):
    """What can be established about this run. Anything else is recorded as "unknown"."""
    from briefing import llm
    return {
        "app_commit": _git_commit(),
        "suite_version": suite_version or "unknown",
        "run_date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "requested_model": "unknown (no --model flag is passed, so Claude Code's default "
                           "for this account is used)",
        "model_actually_used": "unknown (the app does not record the reply's model)",
        "claude_code_version": _claude_version(),
        "timeout_seconds": getattr(llm, "TIMEOUT_SECONDS", "unknown"),
        "claude_options": "claude -p --output-format json --tools '' "
                          "--no-session-persistence --strict-mcp-config",
        "temperature_and_other_sampling_settings": "unknown (not set by the app)",
    }


def run(input_path, output_path, data=None, echo=print):
    """Run every question in `input_path` and write the results to `output_path`.

    Each row is written as soon as it is done, so a run that stops part-way
    still keeps the rows it finished.
    """
    data = load() if data is None else data
    with open(input_path, newline="", encoding="utf-8-sig") as f:
        questions = list(csv.DictReader(f))
    missing = [c for c in TEST_SET_COLUMNS if questions and c not in questions[0]]
    if missing:
        raise SystemExit(f"{input_path} is missing the column(s): {', '.join(missing)}")

    versions = {q.get("suite_version", "") for q in questions} - {""}
    meta = run_metadata(" / ".join(sorted(versions)))

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.with_suffix(".meta.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    # utf-8-sig so that Excel shows characters such as "·" and "–" correctly.
    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for n, q in enumerate(questions, start=1):
            started = time.monotonic()
            try:
                outcome = add_briefing(choose_and_run(q["question"], data))
                run_part = describe(outcome, data)
            except Exception as e:     # a crash must not lose the rows already written
                run_part = dict.fromkeys(RUN_COLUMNS, "")
                run_part.update(outcome="error", observed_action="none",
                                execution_error=f"{type(e).__name__}: {e}",
                                briefing_or_message=f"The run failed: {type(e).__name__}: {e}")
            row = dict.fromkeys(OUTPUT_COLUMNS, "")
            row.update({c: q.get(c, "") for c in TEST_SET_COLUMNS + OPTIONAL_TEST_SET_COLUMNS})
            row.update(run_part)
            row["seconds"] = f"{time.monotonic() - started:.0f}"
            row["app_commit"] = meta["app_commit"]
            row["run_date"] = meta["run_date"]
            writer.writerow(row)
            f.flush()
            echo(f"[{n}/{len(questions)}] {q['id']}: {row['outcome']}"
                 + (f" ({row['analysis']})" if row["analysis"] else "")
                 + (" - briefing withheld" if row["briefing_withheld"] else ""))
    echo(f"\nSaved {len(questions)} rows to {output_path}")
    return output_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--input", default=str(PROJECT / "tests" / "test_set.csv"))
    parser.add_argument("--output", default=None,
                        help="default: results/test_set_results_<date-time>.csv")
    args = parser.parse_args(argv)
    output = args.output or (PROJECT / "results" /
                             f"test_set_results_{datetime.now():%Y-%m-%d_%H%M}.csv")
    run(args.input, output)


if __name__ == "__main__":
    main()
