"""Summarise a scored evaluation file from scripts/run_test_set.py.

    python scripts/summarise_scores.py results/my_run.csv
    python scripts/summarise_scores.py results/my_run.csv --output results/my_run_summary.md

Fill in the "score" column first, using one code per question:

  C   correct analytical response
  RR  rightful refusal with an accurate explanation
  RC  rightful clarification that enables progress
  W   incorrect or materially misleading analytical response
  WR  unwarranted refusal, or a materially incorrect reason for refusing
  UC  unnecessary, inappropriate or unusable clarification
  F   failed or incomplete task

Pass rate     = (C + RR + RC) / scored attempted cases
Non-pass rate = (W + WR + UC + F) / scored attempted cases

Diagnostic counts are reported separately and are NOT scoring categories: technical
execution errors (rows with a recorded execution error), withheld briefings (rows where
the checker withheld the briefing), and materially misleading responses (scored W).
F covers any failed or incomplete task, not only technical errors.

An evaluation is complete only when every question in the test set has a valid score
(26 for the current suite). Anything else is marked INCOMPLETE. This script only
counts: it never decides whether an answer was right.
"""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent

SCORE_CODES = ["C", "RR", "RC", "W", "WR", "UC", "F"]
PASS_CODES = ["C", "RR", "RC"]
NON_PASS_CODES = ["W", "WR", "UC", "F"]
EXPECTED_QUESTIONS = 26


def expected_ids(test_set_path=None):
    path = Path(test_set_path) if test_set_path else PROJECT / "tests" / "test_set.csv"
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [r["id"] for r in csv.DictReader(f)]


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def summarise(rows, ids):
    """Count the scores in `rows` (dicts from the output CSV) against the expected `ids`."""
    problems = []
    if rows and "score" not in rows[0]:
        hint = (" This looks like a historical file that used 'your_score' and older "
                "codes; it cannot be summarised with the current codes."
                if "your_score" in rows[0] else "")
        problems.append(f"The file has no 'score' column.{hint}")

    by_id, duplicates = {}, []
    for r in rows:
        if r.get("id") in by_id:
            duplicates.append(r["id"])
        by_id[r.get("id")] = r
    if duplicates:
        problems.append("Duplicate question ids: " + ", ".join(sorted(set(duplicates))))
    unknown = sorted(set(by_id) - set(ids), key=str)
    if unknown:
        problems.append("Ids not in the test set: " + ", ".join(map(str, unknown)))

    counts = Counter({c: 0 for c in SCORE_CODES})
    invalid, awaiting, not_attempted = [], [], []
    for qid in ids:
        r = by_id.get(qid)
        if r is None or not (r.get("outcome") or "").strip():
            not_attempted.append(qid)
            continue
        score = (r.get("score") or "").strip().upper()
        if not score:
            awaiting.append(qid)
        elif score in SCORE_CODES:
            counts[score] += 1
        else:
            invalid.append(f"{qid}={r['score']!r}")
    if invalid:
        problems.append("Invalid scores (not one of " + " ".join(SCORE_CODES) + "): "
                        + ", ".join(invalid))

    scored = sum(counts.values())
    passes = sum(counts[c] for c in PASS_CODES)
    non_passes = sum(counts[c] for c in NON_PASS_CODES)
    recorded = [qid for qid in ids if by_id.get(qid)]
    errors = [q for q in recorded if (by_id[q].get("execution_error") or "").strip()]
    withheld = [q for q in recorded if (by_id[q].get("briefing_withheld") or "").strip().lower() == "yes"]
    complete = (scored == len(ids) and not not_attempted and not awaiting
                and not invalid and not duplicates and not unknown and not problems)
    return {
        "expected_questions": len(ids),
        "counts": dict(counts),
        "scored": scored,
        "pass_count": passes,
        "non_pass_count": non_passes,
        "pass_rate": passes / scored if scored else None,
        "non_pass_rate": non_passes / scored if scored else None,
        "not_attempted": not_attempted,
        "awaiting_scoring": awaiting,
        "materially_misleading": counts["W"],
        "failed_or_incomplete_tasks": counts["F"],
        "technical_execution_errors": errors,
        "withheld_briefings": withheld,
        "problems": problems,
        "complete": complete,
    }


def _pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def format_summary(s):
    lines = []
    if s["complete"]:
        lines.append(f"COMPLETE: all {s['expected_questions']} questions have a valid score.")
    else:
        lines.append(f"INCOMPLETE: {s['scored']} of {s['expected_questions']} questions "
                     "have a valid score. Do not report these rates as a final result.")
    lines.append("")
    lines.append("Scores: " + "  ".join(f"{c}={s['counts'][c]}" for c in SCORE_CODES))
    lines.append(f"Scored attempted cases: {s['scored']}")
    lines.append(f"Pass rate (C+RR+RC): {s['pass_count']}/{s['scored']} = {_pct(s['pass_rate'])}")
    lines.append(f"Non-pass rate (W+WR+UC+F): {s['non_pass_count']}/{s['scored']} = "
                 f"{_pct(s['non_pass_rate'])}")
    lines.append(f"Not attempted: {len(s['not_attempted'])}"
                 + (f" ({', '.join(s['not_attempted'])})" if s["not_attempted"] else ""))
    lines.append(f"Awaiting scoring: {len(s['awaiting_scoring'])}"
                 + (f" ({', '.join(s['awaiting_scoring'])})" if s["awaiting_scoring"] else ""))
    lines.append(f"Failed or incomplete tasks (F): {s['failed_or_incomplete_tasks']}")
    lines.append("")
    lines.append("Diagnostic counts (separate from the seven scores):")
    lines.append(f"  Materially misleading responses (scored W): {s['materially_misleading']}")
    for label, key in [("Technical execution errors recorded", "technical_execution_errors"),
                       ("Withheld briefings recorded", "withheld_briefings")]:
        ids_ = s[key]
        lines.append(f"  {label}: {len(ids_)}" + (f" ({', '.join(ids_)})" if ids_ else ""))
    for p in s["problems"]:
        lines.append(f"PROBLEM: {p}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("scored_csv")
    parser.add_argument("--test-set", default=None, help="default: tests/test_set.csv")
    parser.add_argument("--output", default=None, help="also save the summary to this file")
    args = parser.parse_args(argv)
    text = format_summary(summarise(read_rows(args.scored_csv), expected_ids(args.test_set)))
    print(text, end="")
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
