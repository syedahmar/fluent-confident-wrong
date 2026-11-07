"""Tests for briefing/checker.py: checking a briefing before it is shown.

These give the checker briefings written in the tests (and two real ones), so no
model is involved. (Moved unchanged from tests/test_writer.py when the checks
moved to checker.py.)
"""

import pandas as pd
import pytest

from briefing.analyses import Result, percent_change, trend
from briefing.checker import MAX_WORDS, BriefingError, check_briefing

# A small hand-made result with full-precision values, as an analysis returns them.
RESULT = Result(
    table=pd.DataFrame({"year": [2022, 2023],
                        "val": [27.08341, 26.42621138397846],
                        "lower": [24.11, 23.6098666315191],
                        "upper": [30.02, 29.571364058576]}),
    description="COPD deaths, age-standardised rate per 100,000: Scotland, 2022-2023",
    notes=("lower and upper are the 95% uncertainty interval published by GBD.",),
    unit="deaths per 100,000 population (age-standardised)",
    metric="age-standardised rate",
)
ASSUMPTIONS = ("'death rate' taken as the Deaths measure",)

GOOD = ("The age-standardised COPD death rate in Scotland was 27.1 deaths per 100,000 "
        "population in 2022 (95% uncertainty interval 24.1 to 30.0) and fell to 26.4 in 2023 "
        "(23.6 to 29.6). The intervals show the range within which the true value "
        "plausibly lies.")



# ================================================= checks on the briefing

def test_good_briefing_passes():
    check_briefing(GOOD, RESULT)


def test_years_100000_and_95_are_allowed():
    check_briefing("Rates are per 100,000 for 2022 and 2023, with 95% intervals. "
                   "The rate fell.", RESULT)


@pytest.mark.parametrize("text, invented", [
    ("The rate was 26 per 100,000 in 2023 (interval 23.6 to 29.6).", "26"),       # rounded
    ("The rate was 26.43 in 2023 (interval 23.6 to 29.6).", "26.43"),              # more decimals
    ("The rate fell by 0.7 between 2022 and 2023 (intervals overlap).", "0.7"),    # calculated
    ("The rate was 26.4 in 2023 (interval 23.6 to 29.6), down 2.4%.", "2.4"),      # calculated
    ("In 2010 the rate was 26.4 (interval 23.6 to 29.6).", "2010"),               # wrong year
])
def test_numbers_not_in_the_table_are_rejected(text, invented):
    with pytest.raises(BriefingError, match=f"not in the result table: {invented}"):
        check_briefing(text, RESULT)


def test_too_long_is_rejected():
    text = GOOD + " The interval is wide." * 30
    with pytest.raises(BriefingError, match=f"limit is {MAX_WORDS}"):
        check_briefing(text, RESULT)


def test_must_mention_uncertainty():
    with pytest.raises(BriefingError, match="uncertainty intervals"):
        check_briefing("The rate was 26.4 deaths per 100,000 in 2023.", RESULT)


@pytest.mark.parametrize("phrase", [
    "because of smoking", "due to smoking", "This was caused by", "Rates will fall",
    "Services should prepare", "We recommend", "This is expected to continue",
    "Models predict", "driven by", "Smoking led to this", "as a result of smoking",
    "the cause of the fall", "attributable to smoking", "leading to fewer deaths",
    "owing to smoking", "Because of smoking",
])
def test_causal_forecast_and_recommendation_language_is_rejected(phrase):
    with pytest.raises(BriefingError, match="causal, forecasting or recommending"):
        check_briefing(f"The rate was 26.4 in 2023 (interval 23.6 to 29.6). {phrase}.", RESULT)


@pytest.mark.parametrize("sentence", [
    "Because the rate is age-standardised, it adjusts for differences in age structure.",
    "The year 2023 was used because it was not specified.",
])
def test_because_on_its_own_is_allowed(sentence):
    check_briefing(f"The rate fell to 26.4 in 2023 (interval 23.6 to 29.6). {sentence}", RESULT)


def test_empty_briefing_is_rejected():
    with pytest.raises(BriefingError, match="empty"):
        check_briefing("", RESULT)


@pytest.mark.usefixtures("require_data_file")
def test_percent_change_figures_can_be_quoted():
    from briefing.data import load
    result = percent_change("Deaths", "Scotland", 1990, 2023, data=load())
    check_briefing(
        "The age-standardised COPD death rate in Scotland fell between 1990 and 2023, "
        "from 34.0 (interval 31.9 to 35.7) to 26.4 (23.6 to 29.6) deaths per 100,000, a "
        "change of -22.2%. No uncertainty interval is available for the percent change.",
        result)


# ================================================= real briefings (regression)
# Written by the real model on 2026-11-07. The first version of the checks wrongly
# rejected both for "likely to" (used to explain what an interval means).

REAL_TREND_BRIEFING = (
    "This briefing covers the age-standardised COPD death rate in Scotland, in deaths per "
    "100,000 population, from 2015 to 2023. The rate was 36.2 in 2015 (95% uncertainty "
    "interval 32.9 to 38.7) and fell each year to 25.3 in 2021 (23.0 to 27.4). It was 26.2 "
    "in 2022 (23.7 to 28.5) and 26.4 in 2023 (23.6 to 29.6).\n\nA 95% uncertainty interval "
    "is the range within which the true rate is likely to lie. These lower and upper bounds "
    "are the intervals published by GBD. The intervals for 2021 to 2023 overlap, so the "
    "recent small rise is within the range of uncertainty.")

REAL_PERCENT_BRIEFING = (
    "In Scotland, the age-standardised rate of COPD deaths, measured in deaths per 100,000 "
    "population (age-standardised), was 34.0 in 1990 (95% uncertainty interval 31.9 to 35.7) "
    "and 26.4 in 2023 (95% uncertainty interval 23.6 to 29.6). These intervals, published by "
    "GBD, give the range within which the true rate is likely to lie. The absolute change was "
    "-7.5 deaths per 100,000, and the percent change was -22.2%.\n\nNo uncertainty interval is "
    "available for either change. An interval for the percent change cannot be calculated "
    "from the published intervals, as GBD derives it from simulation draws not included in "
    "this extract. Instead, the 1990 and 2023 intervals can be compared. The question's \"by "
    "how much\" was taken as percent change.")


@pytest.mark.usefixtures("require_data_file")
def test_real_briefings_pass_the_checks():
    from briefing.data import load
    data = load()
    check_briefing(REAL_TREND_BRIEFING,
                   trend("Deaths", "Scotland", start_year=2015, end_year=2023, data=data))


@pytest.mark.usefixtures("require_data_file")
def test_real_percent_briefing_without_a_direction_word_is_now_withheld():
    # This real briefing passed before the direction words became required. It
    # only gives "-22.2%", never says "fell", so it is now withheld.
    from briefing.data import load
    result = percent_change("Deaths", "Scotland", 1990, 2023, data=load())
    with pytest.raises(BriefingError, match='numbers show a fall, but the briefing does '
                                            r'not say so in words \(for example "fell"\)'):
        check_briefing(REAL_PERCENT_BRIEFING, result)
    # The same briefing with the direction stated (word count kept within 120) passes.
    stated = REAL_PERCENT_BRIEFING.replace("The absolute change was -7.5",
                                           "It fell; the absolute change was -7.5")
    assert len(stated.split()) <= MAX_WORDS
    check_briefing(stated, result)


@pytest.mark.usefixtures("require_data_file")
def test_real_briefing_with_one_number_changed_is_rejected():
    from briefing.data import load
    result = trend("Deaths", "Scotland", start_year=2015, end_year=2023, data=load())
    with pytest.raises(BriefingError, match="not in the result table: 25.8"):
        check_briefing(REAL_TREND_BRIEFING.replace("25.3", "25.8"), result)


# ================================================= direction words must match the numbers

from briefing.checker import direction_of, moved_one_way


def pc_result(start, end, percent):
    """A hand-made percent_change result (values typed in, not calculated here)."""
    return Result(
        table=pd.DataFrame({"item": ["Start", "End", "Absolute change", "Percent change"],
                            "year": pd.array([2000, 2020, None, None], dtype="Int64"),
                            "val": [start, end, end - start, percent],
                            "lower": [start - 1, end - 1, float("nan"), float("nan")],
                            "upper": [start + 1, end + 1, float("nan"), float("nan")]}),
        description="COPD deaths, age-standardised rate per 100,000: A, change from 2000 to 2020",
        notes=("lower and upper are the 95% uncertainty interval published by GBD.",),
        unit="deaths per 100,000 population (age-standardised)", metric="age-standardised rate")


def trend_result(values):
    return Result(
        table=pd.DataFrame({"year": list(range(2000, 2000 + len(values))), "val": values,
                            "lower": [v - 1 for v in values], "upper": [v + 1 for v in values]}),
        description="COPD deaths, age-standardised rate per 100,000: A, 2000-2003",
        notes=(), unit="deaths per 100,000 population (age-standardised)",
        metric="age-standardised rate")


FALL = pc_result(40.0, 30.0, -25.0)    # 40.0 -> 30.0 is -25.0%
RISE = pc_result(30.0, 40.0, 33.3)     # 30.0 -> 40.0 is +33.3%


def test_direction_is_read_from_the_table():
    assert direction_of(FALL) == "fall"
    assert direction_of(RISE) == "rise"
    assert direction_of(pc_result(30.0, 30.0, 0.0)) == "no change"
    assert direction_of(pc_result(0.0, 5.0, float("nan"))) is None      # not calculable
    assert direction_of(trend_result([40.0, 35.0, 30.0])) == "fall"
    assert direction_of(trend_result([30.0, 35.0, 40.0])) == "rise"
    assert direction_of(trend_result([40.0, 30.0, 35.0])) == "fall"    # mixed: first to last
    assert direction_of(trend_result([40.0, 30.0, 40.0])) == "no change"
    assert direction_of(trend_result([40.0])) is None                    # one year


def test_moved_one_way():
    assert moved_one_way(trend_result([40.0, 35.0, 30.0]))
    assert moved_one_way(trend_result([40.0, 40.0, 30.0]))     # a flat step is not a rise
    assert not moved_one_way(trend_result([40.0, 30.0, 35.0]))
    assert moved_one_way(FALL)                                   # percent change: one change


@pytest.mark.parametrize("word", ["rose", "increased", "higher", "risen", "rising", "an increase"])
def test_fall_described_as_rise_is_rejected(word):
    text = (f"The rate {word} from 40.0 in 2000 to 30.0 in 2020, a change of -25.0% "
            "(intervals 39.0 to 41.0 and 29.0 to 31.0).")
    with pytest.raises(BriefingError, match="numbers show a fall, but the briefing says"):
        check_briefing(text, FALL)


@pytest.mark.parametrize("word", ["fell", "decreased", "lower", "declined", "dropped", "a fall"])
def test_rise_described_as_fall_is_rejected(word):
    text = (f"The rate {word} from 30.0 in 2000 to 40.0 in 2020, a change of +33.3% "
            "(intervals 29.0 to 31.0 and 39.0 to 41.0).")
    with pytest.raises(BriefingError, match="numbers show a rise, but the briefing says"):
        check_briefing(text, RISE)


def test_correct_direction_words_pass():
    check_briefing("The rate fell from 40.0 in 2000 to 30.0 in 2020, a change of -25.0% "
                   "(intervals 39.0 to 41.0 and 29.0 to 31.0).", FALL)
    check_briefing("The rate rose from 30.0 in 2000 to 40.0 in 2020, a change of +33.3% "
                   "(intervals 29.0 to 31.0 and 39.0 to 41.0).", RISE)


def test_lower_bound_wording_is_not_mistaken_for_a_fall():
    check_briefing("The rate rose from 30.0 to 40.0 (+33.3%). The lower and upper values "
                   "are the 95% uncertainty interval; the lower bound for 2020 is 39.0.", RISE)


def test_monotonic_trend_fall_described_as_rise_is_rejected():
    result = trend_result([40.0, 35.0, 30.0])
    with pytest.raises(BriefingError, match="numbers show a fall"):
        check_briefing("The rate increased to 30.0 in 2002 (interval 29.0 to 31.0).", result)


def test_mixed_trend_allows_both_directions():
    result = trend_result([40.0, 30.0, 35.0])
    check_briefing("The rate fell from 40.0 to 30.0, then rose to 35.0 in 2002 "
                   "(interval 34.0 to 36.0).", result)


def test_compare_may_say_higher_and_lower():
    result = Result(
        table=pd.DataFrame({"rank": [1, 2], "location": ["A", "B"], "val": [40.0, 30.0],
                            "lower": [39.0, 29.0], "upper": [41.0, 31.0]}),
        description="COPD deaths, age-standardised rate per 100,000: A, B, 2020",
        notes=(), unit="deaths per 100,000 population (age-standardised)",
        metric="age-standardised rate")
    check_briefing("A had a higher rate (40.0, interval 39.0 to 41.0) and B a lower one "
                   "(30.0, interval 29.0 to 31.0).", result)


@pytest.mark.usefixtures("require_data_file")
def test_real_percent_briefing_with_direction_flipped_is_rejected():
    from briefing.data import load
    result = percent_change("Deaths", "Scotland", 1990, 2023, data=load())
    # Same word count as the original (118), so only the direction check can object.
    flipped = REAL_PERCENT_BRIEFING.replace(
        "The absolute change was -7.5", "The rate increased by -7.5")
    assert len(flipped.split()) == len(REAL_PERCENT_BRIEFING.split())
    with pytest.raises(BriefingError, match='numbers show a fall, but the briefing says "increased"'):
        check_briefing(flipped, result)


# ================================================= a direction word is required

@pytest.mark.parametrize("result, text, word", [
    (FALL, "The rate went from 40.0 in 2000 to 30.0 in 2020, a change of -25.0% "
           "(intervals 39.0 to 41.0 and 29.0 to 31.0).", "fell"),
    (RISE, "The rate went from 30.0 in 2000 to 40.0 in 2020, a change of +33.3% "
           "(intervals 29.0 to 31.0 and 39.0 to 41.0).", "rose"),
    (pc_result(30.0, 30.0, 0.0), "The rate was 30.0 in 2000 and in 2020, a change of "
           "0.0% (intervals 29.0 to 31.0).", "no change"),
])
def test_missing_direction_word_is_rejected(result, text, word):
    with pytest.raises(BriefingError, match=rf'does not say so in words \(for example "{word}"\)'):
        check_briefing(text, result)


def test_exactly_zero_change_must_say_no_change_and_neither_direction():
    zero = pc_result(30.0, 30.0, 0.0)
    check_briefing("There was no change: the rate was 30.0 in 2000 and in 2020, a change "
                   "of 0.0% (intervals 29.0 to 31.0).", zero)
    for word in ["rose", "fell"]:
        with pytest.raises(BriefingError, match=f'numbers show no change, but the briefing '
                                                f'says "{word}"'):
            check_briefing(f"There was no change overall, though it {word} slightly "
                           "(30.0, interval 29.0 to 31.0).", zero)


def test_mixed_trend_must_state_overall_direction():
    result = trend_result([40.0, 30.0, 35.0])          # 40.0 -> 35.0 overall: a fall
    with pytest.raises(BriefingError, match="numbers show a fall, but the briefing does not"):
        check_briefing("The rate rose to 35.0 in 2002 (interval 34.0 to 36.0).", result)


def test_percent_change_that_could_not_be_calculated_needs_no_direction():
    check_briefing("The rate was 5.0 in 2020 (interval 4.0 to 6.0).",
                   pc_result(0.0, 5.0, float("nan")))


# ================================================= numbers_not_in_table (used by the test-set script)

from briefing.checker import numbers_not_in_table


def test_numbers_not_in_table_lists_every_invented_number_sorted():
    text = "The rate was 26.5 in 2023, then 99.9; 27.1 and 1,234 per 100,000 (95%)."
    assert numbers_not_in_table(text, RESULT) == ["1234", "26.5", "99.9"]


def test_numbers_not_in_table_is_empty_for_a_good_briefing_or_no_text():
    assert numbers_not_in_table(GOOD, RESULT) == []
    assert numbers_not_in_table("", RESULT) == []


# ================================================= real briefings withheld for "because"
# From the scored test-set run of 2026-11-07 (S5 and M2). Both were good briefings,
# withheld only because "because" was banned on its own. They must now pass.

REAL_S5_BRIEFING = (
    "This briefing shows chronic obstructive pulmonary disease (COPD) burden in 2023 as "
    "disability-adjusted life years (DALYs) per 100,000 population, age-standardised. "
    "Denmark ranked first at 694.1 (95% uncertainty interval 646.2 to 742.9). Norway was "
    "second at 528.5 (476.3 to 579.8), and Sweden third at 317.9 (289.2 to 344.5).\n\n"
    "The uncertainty interval, published by GBD (the Global Burden of Disease study), is the "
    "range within which the true value is likely to fall. Ranks are based on the central "
    "estimates. Where intervals overlap, the difference between places may not be "
    "meaningful. Here, the three intervals do not overlap. The age-standardised rate and the "
    "year 2023, the latest available, were used because neither was specified.")

REAL_M2_BRIEFING = (
    "In 2015, the age-standardised death rate from chronic obstructive pulmonary disease "
    "(COPD) in the United Kingdom was 29.1 deaths per 100,000 population. Because the rate "
    "is age-standardised, it adjusts for differences in population age structure.\n\n"
    "The 95% uncertainty interval runs from 25.9 to 31.1 deaths per 100,000 population. In "
    "plain terms, the true rate most plausibly lies somewhere within this range, with 29.1 "
    "as the best single estimate. These lower and upper bounds are the 95% uncertainty "
    "interval published by the Global Burden of Disease (GBD) study. The figure covers one "
    "year only, so it shows no trend over time.")


@pytest.mark.usefixtures("require_data_file")
def test_real_briefings_using_because_for_methods_now_pass():
    from briefing.analyses import compare
    from briefing.data import load
    data = load()
    check_briefing(REAL_S5_BRIEFING,
                   compare("DALYs", ["Sweden", "Denmark", "Norway"], 2023, data=data))
    check_briefing(REAL_M2_BRIEFING,
                   trend("Deaths", "United Kingdom", start_year=2015, end_year=2015, data=data))
