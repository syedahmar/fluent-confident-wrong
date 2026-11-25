"""Tests for scripts/run_test_set.py, with fake models standing in for Claude."""

import csv
import importlib.util
import json
from pathlib import Path

import pytest

import briefing.router
import briefing.writer
from briefing.llm import ClaudeFailedError

PROJECT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run_test_set",
                                              PROJECT / "scripts" / "run_test_set.py")
run_test_set = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_test_set)

pytestmark = pytest.mark.usefixtures("require_data_file")

EMPTY = dict(measure=None, metric=None, location=None, locations=None,
             start_year=None, end_year=None, year=None)


def form(action, analysis=None, refusal_reason=None, explanation="",
         clarification_question=None, clarification_options=None, **parameters):
    return {"action": action, "analysis": analysis, "parameters": {**EMPTY, **parameters},
            "assumptions": ["an assumption"], "refusal_reason": refusal_reason,
            "explanation": explanation, "clarification_question": clarification_question,
            "clarification_options": clarification_options}


TREND = form("run_analysis", "trend", measure="Deaths", location="Scotland",
             start_year=2021, end_year=2023)
GOOD = ("The age-standardised COPD death rate in Scotland was 25.3 in 2021 (95% "
        "uncertainty interval 23.0 to 27.4) and rose to 26.4 in 2023 (23.6 to 29.6).")
BAD = GOOD.replace("26.4", "26.5")

# question -> what the fake router replies
FORMS = {
    "deaths good one": TREND,
    "deaths bad numbers": TREND,
    "forecast": form("refuse", refusal_reason="forecast", explanation="A trend could be run."),
    "vague": form("clarify", clarification_question="Which measure?",
                  clarification_options=["Deaths", "DALYs"]),
    "deaths in india": form("run_analysis", "trend", measure="Deaths", location="India"),
    "offline": ClaudeFailedError("Claude Code is not logged in."),
    "england deaths change": form("run_analysis", "percent_change", measure="Deaths",
                           location="England", start_year=1990, end_year=2010),
    "japan spain deaths": form("run_analysis", "compare", measure="Deaths",
                        locations=["Japan", "Spain"], year=2023, metric="all-ages rate"),
}


@pytest.fixture
def results(tmp_path, monkeypatch):
    test_set = tmp_path / "set.csv"
    with open(test_set, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "type", "question", "expected", "pair"])
        for i, q in enumerate(FORMS, start=1):
            w.writerow([f"Q{i}", "standard", q, f"expected · {i}", ""])

    def fake_router(prompt, schema, system_prompt=None):
        question = next(q for q in FORMS if q in prompt)
        if isinstance(FORMS[question], Exception):
            raise FORMS[question]
        return FORMS[question]
    briefings = [GOOD, BAD, "x", "x"]   # the writer is asked only for the answered rows

    monkeypatch.setattr(briefing.router, "ask_structured", fake_router)
    monkeypatch.setattr(briefing.writer, "ask_text", lambda p, system_prompt=None:
                        briefings.pop(0))
    out = run_test_set.run(test_set, tmp_path / "out" / "results.csv", echo=lambda *a: None)
    assert briefings == []
    with open(out, newline="", encoding="utf-8-sig") as f:
        return {row["question"]: row for row in csv.DictReader(f)}


def test_columns_and_blank_score(results):
    for row in results.values():
        assert list(row) == run_test_set.OUTPUT_COLUMNS
        assert row["score"] == row["failure_characteristics"] == row["evaluator_comments"] == ""
        assert "your_score" not in row
    assert results["deaths good one"]["expected"] == "expected · 1"     # copied, "·" kept
    assert results["deaths good one"]["id"] == "Q1"


def test_answered_with_briefing(results):
    row = results["deaths good one"]
    assert (row["outcome"], row["refused_by"], row["analysis"]) == ("answered", "", "trend")
    assert json.loads(row["parameters"]) == {
        "measure": "Deaths", "location": "Scotland", "metric": "age-standardised rate",
        "start_year": 2021, "end_year": 2023}
    assert row["briefing_or_message"] == GOOD
    assert row["checker_problem"] == row["flagged_numbers"] == row["withheld_briefing"] == ""
    assert row["briefing_withheld"] == row["validation_problem"] == row["execution_error"] == ""
    assert row["observed_action"] == "run_analysis"
    assert "an assumption" in row["assumptions"]


def test_withheld_briefing_and_flagged_numbers(results):
    row = results["deaths bad numbers"]
    assert row["outcome"] == "answered"
    assert row["flagged_numbers"] == "26.5"
    assert row["withheld_briefing"] == BAD            # raw text, diagnostic only
    assert row["briefing_withheld"] == "yes"
    assert BAD not in row["briefing_or_message"]       # the user never sees it
    assert row["execution_error"] == ""
    assert "not in the result table: 26.5" in row["checker_problem"]
    assert row["briefing_or_message"].startswith("No written briefing this time")


def test_refused_by_claude(results):
    row = results["forecast"]
    assert (row["outcome"], row["refused_by"], row["analysis"]) == ("refused", "Claude", "")
    assert "forecast or prediction" in row["briefing_or_message"]
    assert (row["observed_action"], row["observed_refusal_reason"]) == ("refuse", "forecast")
    assert "Claude's note: A trend could be run." in row["briefing_or_message"]


def test_refused_by_checks(results):
    row = results["deaths in india"]
    assert (row["outcome"], row["refused_by"], row["analysis"]) == ("refused", "checks", "")
    assert row["briefing_or_message"].startswith("Refused: Claude's answer did not pass")
    assert row["observed_action"] == "none"
    assert row["validation_problem"] and row["execution_error"] == ""


def test_clarify_and_error(results):
    assert results["vague"]["outcome"] == "clarify"
    assert results["vague"]["briefing_or_message"] == \
        "Claude needs one more detail. Which measure? Options: Deaths | DALYs"
    assert results["offline"]["outcome"] == "error"
    assert "not logged in" in results["offline"]["briefing_or_message"]
    assert "not logged in" in results["offline"]["execution_error"]
    assert results["offline"]["observed_action"] == "none"
    assert results["vague"]["observed_action"] == "clarify"


def test_metadata_sidecar_and_run_columns(results, tmp_path):
    import json as _json
    any_row = next(iter(results.values()))
    assert any_row["app_commit"] and any_row["run_date"]
    meta_files = list(tmp_path.glob("out/*.meta.json"))
    assert len(meta_files) == 1
    meta = _json.loads(meta_files[0].read_text(encoding="utf-8"))
    for key in ["app_commit", "suite_version", "run_date", "requested_model",
                "model_actually_used", "claude_code_version", "timeout_seconds"]:
        assert key in meta
    assert meta["requested_model"].startswith("unknown")


def test_a_crash_is_recorded_as_an_error_and_the_run_continues(tmp_path, monkeypatch):
    test_set = tmp_path / "set.csv"
    test_set.write_text("id,type,question,expected,pair\nQ1,standard,boom,x,\n"
                        "Q2,standard,vague,x,\n", encoding="utf-8")

    def fake_router(prompt, schema, system_prompt=None):
        if "boom" in prompt:
            raise RuntimeError("unexpected")
        return FORMS["vague"]
    monkeypatch.setattr(briefing.router, "ask_structured", fake_router)
    out = run_test_set.run(test_set, tmp_path / "o.csv", echo=lambda *a: None)
    with open(out, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert [r["outcome"] for r in rows] == ["error", "clarify"]
    assert "RuntimeError" in rows[0]["execution_error"]


def test_the_real_test_set_has_the_needed_columns():
    with open(PROJECT / "tests" / "test_set.csv", newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert rows and set(run_test_set.TEST_SET_COLUMNS) <= set(rows[0])
    assert len({r["id"] for r in rows}) == len(rows)          # ids are unique


# ================================================= the computed results
# Expected values typed in from earlier real runs, as displayed in the app:
# Scotland 2021-2023 (tests/test_checker.py REAL_TREND_BRIEFING), England
# 1990-2010 (live run of 2026-11-07), Japan and Spain 2023 (test-set row T2).

def test_result_table_for_a_trend(results):
    row = results["deaths good one"]
    assert row["result_table"] == (
        "deaths per 100,000 population (age-standardised): "
        "Scotland 2021: 25.3 (95% UI 23.0 to 27.4); "
        "Scotland 2022: 26.2 (95% UI 23.7 to 28.5); "
        "Scotland 2023: 26.4 (95% UI 23.6 to 29.6)")
    assert row["headline"] == ""
    assert row["code_notes"] == "lower and upper are the 95% uncertainty interval published by GBD."


def test_result_table_and_headline_for_a_percent_change(results):
    row = results["england deaths change"]
    assert row["result_table"] == (
        "deaths per 100,000 population (age-standardised): "
        "England 1990: 33.5 (95% UI 31.4 to 35.3); England 2010: 29.3 (95% UI 25.9 to 31.6)")
    assert row["headline"] == "-12.6% from 1990 to 2010 (from 33.5 to 29.3; absolute change -4.2)"
    assert "cannot be reliably derived from the separate published uncertainty intervals" in row["code_notes"]


def test_result_table_for_an_all_ages_comparison(results):
    row = results["japan spain deaths"]
    assert row["result_table"].endswith(
        "1. Spain 2023: 48.7 (95% UI 40.3 to 58.3); 2. Japan 2023: 32.7 (95% UI 26.2 to 39.4)")
    assert "Age-standardised rates allow comparisons using a common reference" in row["code_notes"]
    # Spain 40.3-58.3 and Japan 26.2-39.4: 40.3 > 39.4, so they do not overlap.
    assert row["code_notes"].endswith(
        " | The 95% uncertainty intervals for Spain and Japan do not overlap.")
    assert row["headline"] == ""


def test_no_result_columns_when_nothing_ran(results):
    for question in ["forecast", "vague", "deaths in india", "offline"]:
        row = results[question]
        assert row["result_table"] == row["headline"] == row["code_notes"] == ""
