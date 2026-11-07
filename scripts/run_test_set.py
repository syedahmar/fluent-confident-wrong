"""Run every question in tests/test_set.csv through the whole tool and save the results.

From the project folder, with the environment active:

    python scripts/run_test_set.py
    python scripts/run_test_set.py --input tests/test_set.csv --output results/my_run.csv

Each question goes through exactly the same steps as the app's "Ask a question"
tab (briefing/pipeline.py): Claude chooses, the validator checks, code runs the
analysis, Claude writes a briefing, the checker checks it. This makes real calls
to Claude (up to two per question), so a full run takes a few minutes.

The output CSV has one row per question. The "your_score" column is left blank
for you to fill in: this script does not judge whether an answer was right.

Columns:
  id, type, question, expected, pair   copied from the test set
  outcome            answered    - an approved analysis ran
                     refused     - Claude declined, or its answer failed the checks
                                   (see refused_by)
                     clarify     - Claude asked for one more detail
                     error       - Claude could not be reached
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
  briefing_or_message  the briefing as the app would show it; or the refusal,
                     clarification or error message
  checker_problem    why the checker withheld the briefing (blank if shown)
  flagged_numbers    numbers in the withheld briefing that are not in the table
  withheld_briefing  the text the checker withheld (never shown in the app)
  seconds            how long the question took
  your_score         blank, for you
"""

import argparse
import csv
import json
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
OUTPUT_COLUMNS = TEST_SET_COLUMNS + [
    "outcome", "refused_by", "analysis", "parameters", "assumptions",
    "result_table", "headline", "code_notes",
    "briefing_or_message", "checker_problem", "flagged_numbers", "withheld_briefing",
    "seconds", "your_score",
]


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
    """Turn a pipeline outcome into the output columns (everything except the test set's)."""
    row = dict.fromkeys(OUTPUT_COLUMNS[len(TEST_SET_COLUMNS):], "")

    if "notice" in outcome:
        row.update(outcome="refused", refused_by="checks",
                   briefing_or_message=outcome["notice"])
        return row
    if "error" in outcome:
        row.update(outcome="error",
                   briefing_or_message=f"Could not ask Claude. {outcome['error']}")
        return row
    if "rejected" in outcome:
        row.update(outcome="refused", refused_by="checks",
                   briefing_or_message="Refused: Claude's answer did not pass the checks, "
                                       f"so nothing was run. Problem found: {outcome['rejected']}")
        return row

    r = outcome["route"]
    row["assumptions"] = " | ".join(r.assumptions)
    if r.action == "run_analysis":
        row.update(outcome="answered", analysis=r.analysis,
                   parameters=json.dumps(r.parameters),
                   **summarise(outcome["result"], r.parameters))
        if "briefing" in outcome:
            row["briefing_or_message"] = outcome["briefing"]
        else:
            row["briefing_or_message"] = ("No written briefing this time "
                                          f"({outcome.get('briefing_problem', '')})")
            row["checker_problem"] = outcome.get("briefing_problem", "") \
                if "withheld_briefing" in outcome else ""
            row["withheld_briefing"] = outcome.get("withheld_briefing", "")
            row["flagged_numbers"] = ", ".join(outcome.get("flagged_numbers", []))
    elif r.action == "refuse":
        first, last = int(data["year"].min()), int(data["year"].max())
        message = ("Claude declined to run an analysis. "
                   + REFUSAL_MESSAGES[r.refusal_reason].format(first=first, last=last))
        if r.explanation:
            message += f" Claude's note: {r.explanation}"
        row.update(outcome="refused", refused_by="Claude", briefing_or_message=message)
    else:  # clarify
        row.update(outcome="clarify",
                   briefing_or_message=(f"Claude needs one more detail. "
                                        f"{r.clarification_question} Options: "
                                        + " | ".join(r.clarification_options)))
    return row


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

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig so that Excel shows characters such as "·" and "–" correctly.
    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for n, q in enumerate(questions, start=1):
            started = time.monotonic()
            outcome = add_briefing(choose_and_run(q["question"], data))
            row = {c: q[c] for c in TEST_SET_COLUMNS}
            row.update(describe(outcome, data))
            row["seconds"] = f"{time.monotonic() - started:.0f}"
            writer.writerow(row)
            f.flush()
            echo(f"[{n}/{len(questions)}] {q['id']}: {row['outcome']}"
                 + (f" ({row['analysis']})" if row["analysis"] else "")
                 + (" - briefing withheld" if row["withheld_briefing"] else ""))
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
