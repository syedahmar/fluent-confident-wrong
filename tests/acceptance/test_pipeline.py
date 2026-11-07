"""Tests for briefing/pipeline.py: the path a question takes, shared by the app and
scripts/run_test_set.py. Fake models stand in for Claude; no real calls are made."""

import pytest

import briefing.router
import briefing.writer
from briefing.llm import ClaudeFailedError
from briefing.pipeline import REFUSAL_MESSAGES, add_briefing, choose_and_run
from briefing.router import REFUSAL_REASONS

pytestmark = pytest.mark.usefixtures("require_data_file")

EMPTY = dict(measure=None, metric=None, location=None, locations=None,
             start_year=None, end_year=None, year=None)


def form(action, analysis=None, refusal_reason=None, **parameters):
    return {"action": action, "analysis": analysis, "parameters": {**EMPTY, **parameters},
            "assumptions": [], "refusal_reason": refusal_reason, "explanation": "",
            "clarification_question": None, "clarification_options": None}


SCOTLAND_TREND = form("run_analysis", "trend", measure="Deaths", location="Scotland",
                      start_year=2021, end_year=2023)
# Values for Scotland 2021-2023 as displayed (see tests/test_checker.py, REAL_TREND_BRIEFING).
GOOD = ("The age-standardised COPD death rate in Scotland was 25.3 in 2021 (95% "
        "uncertainty interval 23.0 to 27.4) and rose to 26.4 in 2023 (23.6 to 29.6).")


@pytest.fixture
def data():
    from briefing.data import load
    return load()


@pytest.fixture
def claude(monkeypatch):
    """Install fake replies: claude(form_reply, briefing_reply)."""
    def install(form_reply, briefing_reply=None):
        def fake_router(prompt, schema, system_prompt=None):
            if isinstance(form_reply, Exception):
                raise form_reply
            return form_reply

        def fake_writer(prompt, system_prompt=None):
            if isinstance(briefing_reply, Exception):
                raise briefing_reply
            return briefing_reply
        monkeypatch.setattr(briefing.router, "ask_structured", fake_router)
        monkeypatch.setattr(briefing.writer, "ask_text", fake_writer)
    return install


def test_every_refusal_reason_has_a_message():
    assert set(REFUSAL_MESSAGES) == set(REFUSAL_REASONS)


def test_empty_question_is_a_notice(data):
    assert choose_and_run("   ", data) == {"question": "   ",
                                            "notice": "Please type a question first."}


def test_approved_analysis_runs_and_good_briefing_is_kept(data, claude):
    claude(SCOTLAND_TREND, GOOD)
    outcome = add_briefing(choose_and_run("Scotland deaths 2021 to 2023", data))
    assert outcome["route"].analysis == "trend"
    assert list(outcome["result"].table["year"]) == [2021, 2022, 2023]
    assert outcome["briefing"] == GOOD
    assert "briefing_problem" not in outcome and "withheld_briefing" not in outcome


def test_withheld_briefing_keeps_its_text_and_flagged_numbers(data, claude):
    bad = GOOD.replace("26.4", "26.5").replace("25.3", "99.9")
    claude(SCOTLAND_TREND, bad)
    outcome = add_briefing(choose_and_run("Scotland deaths 2021 to 2023", data))
    assert "briefing" not in outcome
    assert outcome["withheld_briefing"] == bad
    assert outcome["flagged_numbers"] == ["26.5", "99.9"]
    assert "not in the result table: 26.5, 99.9" in outcome["briefing_problem"]


def test_withheld_for_another_reason_has_no_flagged_numbers(data, claude):
    claude(SCOTLAND_TREND, GOOD + " Services should prepare.")
    outcome = add_briefing(choose_and_run("Scotland deaths 2021 to 2023", data))
    assert outcome["flagged_numbers"] == []
    assert "causal, forecasting or recommending" in outcome["briefing_problem"]


def test_writer_failure_is_a_problem_not_a_withheld_briefing(data, claude):
    claude(SCOTLAND_TREND, ClaudeFailedError("timeout"))
    outcome = add_briefing(choose_and_run("Scotland deaths 2021 to 2023", data))
    assert outcome["briefing_problem"] == "timeout"
    assert "withheld_briefing" not in outcome and "result" in outcome


def test_refusal_runs_nothing_and_asks_for_no_briefing(data, claude):
    claude(form("refuse", refusal_reason="forecast"), AssertionError("writer called"))
    outcome = add_briefing(choose_and_run("COPD deaths in 2035", data))
    assert outcome["route"].action == "refuse" and "result" not in outcome


def test_choice_outside_the_data_is_rejected(data, claude):
    claude(form("run_analysis", "trend", measure="Deaths", location="India"))
    outcome = choose_and_run("COPD deaths in India", data)
    assert set(outcome) == {"question", "rejected"}


def test_claude_unreachable_is_an_error(data, claude):
    claude(ClaudeFailedError("not logged in"))
    assert choose_and_run("anything", data) == {"question": "anything",
                                                 "error": "not logged in"}


# ================================================= the code's notes include interval overlaps

import pandas as pd

from briefing.analyses import Result
from briefing.pipeline import code_notes, overlap_note


def compare_result(rows, notes=("a note",)):
    """A hand-made compare result: rows of (place, lower, upper), rank order."""
    return Result(table=pd.DataFrame({"rank": list(range(1, len(rows) + 1)),
                                      "location": [r[0] for r in rows],
                                      "val": [(r[1] + r[2]) / 2 for r in rows],
                                      "lower": [r[1] for r in rows], "upper": [r[2] for r in rows]}),
                  description="t", notes=notes, unit="u", metric="age-standardised rate")


def test_overlap_note_wording():
    assert overlap_note(compare_result([("A", 35.0, 45.0), ("B", 33.0, 43.0)])) == \
        "The 95% uncertainty intervals for A and B overlap."
    assert overlap_note(compare_result([("A", 35.0, 45.0), ("B", 18.0, 22.0)])) == \
        "The 95% uncertainty intervals for A and B do not overlap."
    assert overlap_note(compare_result([("A", 35.0, 45.0), ("B", 33.0, 43.0), ("C", 30.0, 40.0)])) \
        == "All of these places' 95% uncertainty intervals overlap one another."
    assert overlap_note(compare_result([("A", 35.0, 45.0), ("B", 23.0, 27.0), ("C", 10.0, 20.0)])) \
        == "None of these places' 95% uncertainty intervals overlap."
    assert overlap_note(compare_result([("A", 35.0, 45.0), ("B", 33.0, 43.0), ("C", 18.0, 22.0)])) \
        == "These pairs of 95% uncertainty intervals overlap: A and B. No other pairs overlap."


def test_code_notes_add_the_overlap_note_after_the_analysis_notes():
    r = compare_result([("A", 35.0, 45.0), ("B", 18.0, 22.0)])
    assert code_notes(r) == ("a note", "The 95% uncertainty intervals for A and B do not overlap.")


def test_trends_and_percent_changes_get_no_overlap_note(data):
    from briefing.analyses import percent_change, trend
    for result in [trend("Deaths", "Scotland", data=data),
                   percent_change("Deaths", "Scotland", 1990, 2023, data=data)]:
        assert code_notes(result) == tuple(result.notes)
