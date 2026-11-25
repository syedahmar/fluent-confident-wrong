"""Tests of the REFERENCE router and writer rules (branch `complete` only).

These check the exact wording of the reference solution, so they live here and not
in tests/acceptance: a participant's own instructions will word things differently
and must not be failed for it. They show what the finished rules say.
"""

import pandas as pd

from briefing.checker import MAX_WORDS
from briefing.router import build_instructions
from briefing.writer import INSTRUCTIONS

SMALL = pd.DataFrame(
    [dict(measure=m, location=loc, sex="Both", age="Age-standardized", cause="COPD",
          metric="Rate", year=y, val=1.0, upper=2.0, lower=0.5)
     for m in ["Deaths", "Prevalence"] for loc in ["A", "B", "C"] for y in range(2000, 2006)]
)


# ---------------------------------------------------------------- router rules

def test_instructions_distinguish_measure_from_metric_and_leave_the_metric_null():
    text = build_instructions(SMALL)
    for phrase in ["The measure is WHAT is counted",
                   "The metric is HOW it is",
                   '"Death rate" names the measure Deaths',
                   "Metric: leave it null unless the question explicitly asks for one",
                   "Never clarify\n  because the metric is missing",
                   "metric not stated -> null"]:
        assert phrase in text


def test_instructions_map_explicit_counts_and_crude_rates_to_their_metrics():
    text = build_instructions(SMALL)
    assert '"total number\n    of deaths"' in text and 'metric "number"' in text
    assert '"how many people"' in text
    assert '"crude rate", "all-age\n    rate"' in text and 'metric "all-ages rate"' in text


def test_instructions_make_a_single_year_lookup_a_trend_with_equal_years():
    text = build_instructions(SMALL)
    assert "ONE year" in text and "trend with\n  start_year and end_year both set to that year" in text
    assert "(2005 for the latest year)" in text      # SMALL's last year, not hard-coded


def test_instructions_say_what_unstated_years_do():
    text = build_instructions(SMALL)
    assert "leave an unstated start or end year null" in text
    assert "for\n  a compare leave an unstated year null (the latest year)" in text


def test_instructions_clarify_only_for_a_missing_measure_or_location():
    text = build_instructions(SMALL)
    assert "no location is given for trend or percent_change" in text
    assert "ALWAYS clarify when the question does not name a measure" in text
    assert "Clarify only when a missing detail" in text


def test_instructions_separate_unsupported_requests_from_clarifiable_ones():
    text = build_instructions(SMALL)
    assert "REFUSE OR CLARIFY?" in text
    assert "Refuse when no approved analysis could answer the question even with more detail" in text
    assert "so that the option combined with the original question runs one approved" in text


def test_instructions_handle_significance_questions_descriptively():
    text = build_instructions(SMALL)
    assert "QUESTIONS ABOUT STATISTICAL SIGNIFICANCE" in text
    assert "The app runs no statistical tests" in text
    assert "and do not refuse" in text
    assert "Never claim in any text that a difference is, or is not,\n  statistically significant" in text


# ---------------------------------------------------------------- writer rules

def test_instructions_prohibit_every_phrase_the_checker_rejects():
    # The writer must be told every phrase the checker would reject, so a briefing
    # is not withheld for wording the model was never warned about.
    for phrase in ["because of", "due to", "caused by", "cause of", "causes of", "led to",
                   "leads to", "leading to", "driven by", "as a result of", "attributed to",
                   "owing to", "will", "forecast", "predict", "project", "projected",
                   "projection", "expect", "should", "recommend", "must", "ought"]:
        assert f'"{phrase}"' in INSTRUCTIONS, phrase


def test_instructions_allow_because_when_it_explains_the_method():
    assert 'including "because" when it explains the method' in INSTRUCTIONS


def test_instructions_allow_saying_no_significance_test_was_run_but_nothing_more():
    assert "No statistical significance test has been run. You may say so." in INSTRUCTIONS
    assert "Do not say or imply" in INSTRUCTIONS and "statistically significant" in INSTRUCTIONS
    assert "report it only as the Overlap lines state" in INSTRUCTIONS
    # No blanket ban on the word: it would also block "no significance test was run".
    assert 'do not use the word "significant"' not in INSTRUCTIONS.lower()


def test_instructions_ask_for_about_80_to_100_words_within_the_limit():
    assert f"At most {MAX_WORDS} words; aim for about 80 to 100 when practical" in INSTRUCTIONS
    assert "just to be shorter" in INSTRUCTIONS
    assert MAX_WORDS == 120
