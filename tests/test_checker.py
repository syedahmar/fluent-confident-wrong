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


# ================================================= highest / lowest must match code's facts

from briefing.checker import extremes


def test_extremes_are_worked_out_from_the_displayed_table():
    assert extremes(trend_result([40.0, 30.0, 35.0])) == {
        "highest": ("40.0", ["2000"]), "lowest": ("30.0", ["2001"])}
    # Ties as displayed (rounded to 1 decimal place) list every year.
    assert extremes(trend_result([5.71, 6.0, 5.69])) == {
        "highest": ("6.0", ["2001"]), "lowest": ("5.7", ["2000", "2002"])}
    assert extremes(trend_result([40.0])) is None                       # one value
    assert extremes(trend_result([30.0, 30.0])) is None                 # all the same
    assert extremes(FALL) is None                                        # percent change


COMPARE = Result(
    table=pd.DataFrame({"rank": [1, 2, 3], "location": ["A", "B", "C"],
                        "val": [40.0, 30.0, 20.0], "lower": [39.0, 29.0, 19.0],
                        "upper": [41.0, 31.0, 21.0]}),
    description="COPD deaths, age-standardised rate per 100,000: A, B, C, 2020",
    notes=(), unit="deaths per 100,000 population (age-standardised)",
    metric="age-standardised rate")
MIXED = trend_result([40.0, 30.0, 35.0])        # 2000: 40.0, 2001: 30.0, 2002: 35.0
TAIL = " (intervals 39.0 to 41.0, 29.0 to 31.0 and 34.0 to 36.0)."


def test_extremes_for_a_comparison_are_places():
    assert extremes(COMPARE) == {"highest": ("40.0", ["A"]), "lowest": ("20.0", ["C"])}


@pytest.mark.parametrize("text", [
    "The rate fell overall. The highest value was 40.0 in 2000, and the lowest was "
    "30.0 in 2001" + TAIL,
    "The rate fell overall, from its peak of 40.0 in 2000" + TAIL,
    "The rate fell overall. In 2001 it reached its lowest point, 30.0" + TAIL,
    "The rate fell overall; the true value most likely lies within each interval" + TAIL,
    "The rate fell overall; at least one interval is wide" + TAIL,
])
def test_superlatives_matching_the_facts_pass(text):
    check_briefing(text, MIXED)


@pytest.mark.parametrize("text, word", [
    # The model compared numbers itself and got it wrong.
    ("The rate fell overall. The lowest value was 35.0 in 2002" + TAIL, "lowest"),
    ("The rate fell overall, with a peak of 35.0 in 2002" + TAIL, "peak"),
    # Right value, wrong year.
    ("The rate fell overall. The highest value was 40.0 in 2002" + TAIL, "highest"),
    # Highest and lowest swapped within one sentence.
    ("The rate fell overall. The highest value was 30.0 in 2001 and the lowest was "
     "40.0 in 2000" + TAIL, "highest"),
    # No value given with the word at all.
    ("The rate fell overall, and 2000 saw the most deaths" + TAIL, "most"),
])
def test_superlatives_not_matching_the_facts_are_rejected(text, word):
    with pytest.raises(BriefingError, match=f'The briefing says "{word}", but code worked out'):
        check_briefing(text, MIXED)


def test_superlatives_where_code_found_no_extremes_are_rejected():
    with pytest.raises(BriefingError, match='says "largest", but code found no highest'):
        check_briefing("The rate fell from 40.0 in 2000 to 30.0 in 2020, the largest change, "
                       "-25.0% (intervals 39.0 to 41.0 and 29.0 to 31.0).", FALL)


def test_comparison_superlatives_must_name_the_right_place():
    check_briefing("A ranked highest at 40.0 (interval 39.0 to 41.0) and C lowest at 20.0 "
                   "(19.0 to 21.0).", COMPARE)
    with pytest.raises(BriefingError, match='says "lowest"'):
        check_briefing("A ranked highest at 40.0 (interval 39.0 to 41.0) and B lowest at "
                       "30.0 (29.0 to 31.0).", COMPARE)


# Real briefings from the test-set runs (M4 first run, M1 newest run): the model
# compared values itself. Both happen to be right, so they pass; with one number
# changed they are withheld.

REAL_M4_SENTENCE = ("The rate fell from 16.7 (95% uncertainty interval 15.1 to 18.0) in 1990 "
                    "to 9.2 (8.1 to 10.3) in 2023, although values went both up and down in "
                    "between. The highest value in the table was 17.1 (15.3 to 18.3) in 1998, "
                    "and the lowest was 8.2 (7.2 to 9.2) in 2021.")
REAL_M1_SENTENCE = ("Over the whole period the rate fell, from 12.4 in 1990 (95% uncertainty "
                    "interval 10.8 to 13.6) to 7.0 in 2023 (5.8 to 8.4). The lowest values were "
                    "5.7 in 2020 (4.7 to 6.4) and 5.7 in 2021 (4.8 to 6.4).")


@pytest.mark.usefixtures("require_data_file")
def test_real_superlatives_are_checked_against_code():
    from briefing.data import load
    data = load()
    france = trend("Deaths", "France", data=data)
    japan = trend("Deaths", "Japan", data=data)
    check_briefing(REAL_M4_SENTENCE, france)
    check_briefing(REAL_M1_SENTENCE, japan)
    with pytest.raises(BriefingError, match='says "highest"'):
        # 16.9 is in the table (1996), but it is not the highest value.
        check_briefing(REAL_M4_SENTENCE.replace("17.1 (15.3 to 18.3) in 1998",
                                                "16.9 (15.2 to 18.1) in 1996"), france)


# ================================================= interval overlaps must match code's facts

from briefing.checker import overlaps


def compare_result(rows):
    """A hand-made compare result: rows of (place, value, lower, upper), rank order."""
    return Result(
        table=pd.DataFrame({"rank": list(range(1, len(rows) + 1)),
                            "location": [r[0] for r in rows], "val": [r[1] for r in rows],
                            "lower": [r[2] for r in rows], "upper": [r[3] for r in rows]}),
        description="COPD deaths, age-standardised rate per 100,000: places, 2020",
        notes=(), unit="deaths per 100,000 population (age-standardised)",
        metric="age-standardised rate")


# A 35.0-45.0 and B 33.0-43.0 overlap; C 18.0-22.0 overlaps neither.
THREE = compare_result([("A", 40.0, 35.0, 45.0), ("B", 38.0, 33.0, 43.0), ("C", 20.0, 18.0, 22.0)])
TWO_APART = compare_result([("A", 40.0, 35.0, 45.0), ("C", 20.0, 18.0, 22.0)])


def test_overlaps_are_worked_out_for_every_pair():
    assert overlaps(THREE) == {("A", "B"): True, ("A", "C"): False, ("B", "C"): False}
    # Touching intervals (30.0 and 30.0) count as overlapping.
    touching = compare_result([("A", 35.0, 30.0, 40.0), ("B", 25.0, 20.0, 30.0)])
    assert overlaps(touching) == {("A", "B"): True}
    assert overlaps(trend_result([40.0, 30.0])) is None
    assert overlaps(FALL) is None


def test_overlaps_use_the_intervals_as_displayed():
    # Unrounded, 30.04 > 30.02 (apart); as displayed both are 30.0 (touching).
    r = compare_result([("A", 35.0, 30.04, 40.0), ("B", 25.0, 20.0, 30.02)])
    assert overlaps(r) == {("A", "B"): True}


@pytest.mark.parametrize("sentence", [
    "The intervals for A and B overlap.",
    "The intervals for A and C do not overlap.",
    "C's interval does not overlap with any other place's.",
    "The intervals of A and B overlap, but C's does not overlap with either.",
    "Where uncertainty intervals overlap, the difference between places may not be meaningful.",
    "Where intervals overlap, as they do for A and B, the order is uncertain.",
    "Some of the intervals overlap.",
    "Overlap or non-overlap of the reported uncertainty intervals is not a formal "
    "statistical test of the difference between estimates.",
])
def test_overlap_claims_matching_code_pass(sentence):
    check_briefing(f"Each 95% uncertainty interval is shown. {sentence}", THREE)


@pytest.mark.parametrize("sentence, truth", [       # truth: what code worked out
    ("The intervals for A and C overlap.", "A and C do not overlap"),
    ("The intervals for A and B do not overlap.", "A and B overlap"),
    ("The intervals for A and B don't overlap.", "A and B overlap"),
    ("C's interval overlaps with the others.", "A and C do not overlap"),
    ("None of the intervals overlap.", "A and B overlap"),
    ("Where intervals overlap, as they do for A and C, the order is uncertain.",
     "A and C do not overlap"),
])
def test_overlap_claims_contradicting_code_are_rejected(sentence, truth):
    with pytest.raises(BriefingError, match=f"code worked out that the intervals for {truth}"):
        check_briefing(f"Each 95% uncertainty interval is shown. {sentence}", THREE)


def test_with_two_places_an_unnamed_claim_is_about_that_pair():
    check_briefing("The 95% uncertainty intervals do not overlap.", TWO_APART)
    with pytest.raises(BriefingError, match="A and C do not overlap"):
        check_briefing("The two 95% uncertainty intervals overlap.", TWO_APART)


def test_overlap_wording_is_not_checked_for_trends():
    # "The intervals for 2021 to 2023 overlap" is about years; no facts for trends.
    check_briefing("The rate fell from 40.0 to 30.0. The intervals overlap (39.0 to 41.0, "
                   "29.0 to 31.0).", trend_result([40.0, 30.0]))


@pytest.mark.usefixtures("require_data_file")
def test_real_t7_briefing_overlap_claim_is_checked():
    # Test-set T7 (2026-11-07 first run): Wales 25.2-31.9 and England 21.6-25.9 overlap.
    from briefing.analyses import compare
    from briefing.data import load
    result = compare("Deaths", ["England", "Wales"], 2023, data=load())
    real = ("Wales ranked first at 28.9 (95% uncertainty interval 25.2 to 31.9), and England "
            "ranked second at 24.0 (95% uncertainty interval 21.6 to 25.9). The two intervals "
            "overlap, so the difference between Wales and England may not be meaningful.")
    check_briefing(real, result)
    with pytest.raises(BriefingError, match="Wales and England overlap"):
        check_briefing(real.replace("The two intervals overlap", "The two intervals do not "
                                    "overlap"), result)


# Ireland and Northern Ireland are both in the data: one name must not match inside the other.
IRELANDS = compare_result([("Northern Ireland", 40.0, 35.0, 45.0), ("Wales", 38.0, 33.0, 43.0),
                           ("Ireland", 20.0, 18.0, 22.0)])


def test_ireland_is_not_found_inside_northern_ireland():
    # About Northern Ireland and Wales only (they overlap): passes.
    check_briefing("The 95% intervals for Northern Ireland and Wales overlap.", IRELANDS)
    # Northern Ireland ranked highest at 40.0: passes; "Ireland" alone would be wrong.
    check_briefing("Northern Ireland ranked highest at 40.0 (95% interval 35.0 to 45.0).",
                   IRELANDS)
    with pytest.raises(BriefingError, match='says "highest"'):
        check_briefing("Ireland ranked highest at 40.0 (95% interval 35.0 to 45.0).", IRELANDS)
    with pytest.raises(BriefingError, match="Northern Ireland and Ireland do not overlap"):
        check_briefing("The 95% intervals for Northern Ireland and Ireland overlap.", IRELANDS)


@pytest.mark.parametrize("result", [THREE, TWO_APART])
def test_echoing_the_ranking_note_is_not_an_overlap_claim(result):
    # Whatever the pairs do, the ranking note only says overlap is not a formal test.
    from briefing.analyses import RANKING_NOTE
    check_briefing(f"Each 95% uncertainty interval is shown. {RANKING_NOTE}", result)


def test_every_code_note_can_be_echoed_in_a_briefing_without_tripping_the_wording_checks():
    import briefing.analyses as analyses
    from briefing.checker import _FALL_WORDS, _FORBIDDEN, _RISE_WORDS
    for name in ["UNCERTAINTY_NOTE", "NUMBER_NOTE", "RANKING_NOTE", "FAIR_COMPARISON_NOTE",
                 "PERCENT_CHANGE_NOTE", "CRUDE_TREND_NOTE"]:
        text = getattr(analyses, name)
        assert not _FORBIDDEN.search(text), name
        assert not _RISE_WORDS.search(text) and not _FALL_WORDS.search(text), name


def test_saying_that_no_significance_test_was_run_is_allowed():
    check_briefing("Each 95% uncertainty interval is shown. No statistical significance "
                   "test was run. The intervals for A and B overlap.", THREE)


# The method statement from the ranking note is exempt; a wrong overlap claim next to
# it is not. THREE: A and B overlap, A and C and B and C do not.
METHOD = ("Overlap or non-overlap of the reported uncertainty intervals is not a formal "
          "statistical test of the difference between estimates")


@pytest.mark.parametrize("briefing", [
    f"Each 95% uncertainty interval is shown. {METHOD}.",
    f"Each 95% uncertainty interval is shown. The intervals for A and B overlap. {METHOD}.",
    f"Each 95% uncertainty interval is shown. The intervals for A and B overlap, and {METHOD.lower()}.",
    f"Each 95% uncertainty interval is shown. The intervals for A and C do not overlap; {METHOD.lower()}.",
])
def test_method_statement_with_a_correct_claim_passes(briefing):
    check_briefing(briefing, THREE)


@pytest.mark.parametrize("briefing, truth", [
    # wrong claim in the same sentence, before and after the method statement
    (f"Each 95% uncertainty interval is shown. {METHOD}, but the intervals for A and C overlap.",
     "A and C do not overlap"),
    (f"Each 95% uncertainty interval is shown. The intervals for A and C overlap, and {METHOD.lower()}.",
     "A and C do not overlap"),
    (f"Each 95% uncertainty interval is shown. The intervals for A and B do not overlap, "
     f"and {METHOD.lower()}.", "A and B overlap"),
    # wrong claim in the very same clause (no separator at all)
    (f"Each 95% uncertainty interval is shown. The intervals for A and B do not overlap and {METHOD.lower()}.",
     "A and B overlap"),
    # a wrong claim elsewhere, with the method statement in its own sentence
    (f"Each 95% uncertainty interval is shown. {METHOD}. The intervals for A and C overlap.",
     "A and C do not overlap"),
])
def test_method_statement_does_not_hide_a_wrong_overlap_claim(briefing, truth):
    with pytest.raises(BriefingError, match=f"code worked out that the intervals for {truth}"):
        check_briefing(briefing, THREE)


@pytest.mark.parametrize("sentence", [
    "Overlap of the intervals is a test of the difference between estimates.",
    "Overlap or non-overlap of the intervals proves the places differ.",
])
def test_only_the_exact_method_statement_is_exempt(sentence):
    # Other sentences about overlap still go through the normal overlap check, which
    # reads "overlap" as a claim that must match code (here A and C do not overlap).
    with pytest.raises(BriefingError, match="code worked out"):
        check_briefing(f"Each 95% uncertainty interval is shown. {sentence}", TWO_APART)
