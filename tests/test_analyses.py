"""Tests for briefing/analyses.py.

Two kinds of test:

1. Real-data tests. The expected values are read straight from the CSV text
   with Python's built-in csv module. That reader shares no code with
   briefing/data.py or briefing/analyses.py, so a mistake in the app code
   cannot also hide in the expected answer.
2. Hand-made-data tests. A tiny table with round numbers is written out in
   this file, and the expected answers are typed in as plain numbers. These
   cover ties, zeros, missing years and every kind of bad request.
"""

import csv
import math

import pandas as pd
import pytest

from briefing.analyses import AnalysisError, compare, percent_change, trend

# Real-data tests fail with a clear message if the data file is missing
# (see require_data_file in conftest.py). They are never skipped.
real_data = pytest.mark.usefixtures("require_data_file")

# What each metric choice means in the CSV: (age_name, metric_name).
# Written out here on purpose rather than imported from the app.
CSV_ROWS_FOR_METRIC = {
    "age-standardised rate": ("Age-standardized", "Rate"),
    "all-ages rate": ("All ages", "Rate"),
    "number": ("All ages", "Number"),
}
CSV_MEASURE = {"Deaths": "Deaths", "Prevalence": "Prevalence",
               "DALYs": "DALYs (Disability-Adjusted Life Years)"}
UK_NATIONS = ["England", "Scotland", "Wales", "Northern Ireland"]

# Key phrases each note must contain, typed in by hand (not imported from the
# app), so a note that is changed, emptied or wrongly worded fails the tests.
POPULATION_PHRASE = "Counts reflect the size and age structure of the population"
RANKING_PHRASE = "is not a formal statistical test of the difference between estimates"
NO_INTERVAL_PHRASE = "cannot be reliably derived from the separate published uncertainty intervals"


def has_note(result, phrase):
    return any(phrase in note for note in result.notes)


# ====================================================== reading the raw CSV

@pytest.fixture(scope="module")
def csv_values(require_data_file):
    """Every row of the CSV as {(measure, location, age, metric, year): (val, lower, upper)}."""
    values = {}
    with open(require_data_file, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["measure_name"], row["location_name"], row["age_name"],
                   row["metric_name"], int(row["year"]))
            values[key] = (float(row["val"]), float(row["lower"]), float(row["upper"]))
    return values


def from_csv(csv_values, measure, location, metric, year):
    age, metric_name = CSV_ROWS_FOR_METRIC[metric]
    return csv_values[(CSV_MEASURE[measure], location, age, metric_name, year)]


@real_data
def test_csv_reader_matches_lines_read_by_eye(csv_values):
    # Lines 34 and 1726 of gbd_copd_v1.csv, copied by hand.
    assert from_csv(csv_values, "Deaths", "Scotland", "age-standardised rate", 1990) == (
        33.97275022175829, 31.938584830199588, 35.73602043879797)
    assert from_csv(csv_values, "Deaths", "Scotland", "age-standardised rate", 2023) == (
        26.42621138397846, 23.6098666315191, 29.571364058576)


# ====================================================== real-data tests

@real_data
@pytest.mark.parametrize("metric", list(CSV_ROWS_FOR_METRIC))
@pytest.mark.parametrize("measure", ["Deaths", "DALYs", "Prevalence"])
def test_trend_matches_csv_every_year(csv_values, measure, metric):
    result = trend(measure, "Scotland", metric, 1990, 2023)
    assert list(result.table["year"]) == list(range(1990, 2024))
    for row in result.table.itertuples():
        expected = from_csv(csv_values, measure, "Scotland", metric, row.year)
        assert (row.val, row.lower, row.upper) == pytest.approx(expected, rel=1e-12)


@real_data
def test_trend_default_metric_is_age_standardised_rate(csv_values):
    result = trend("Deaths", "Japan", start_year=2010, end_year=2012)
    for row in result.table.itertuples():
        expected = from_csv(csv_values, "Deaths", "Japan", "age-standardised rate", row.year)
        assert (row.val, row.lower, row.upper) == pytest.approx(expected, rel=1e-12)
    assert "age-standardised rate per 100,000" in result.description


@real_data
@pytest.mark.parametrize("metric", list(CSV_ROWS_FOR_METRIC))
def test_compare_values_and_ranks_match_csv(csv_values, metric):
    result = compare("Deaths", UK_NATIONS, 2023, metric)
    expected = {loc: from_csv(csv_values, "Deaths", loc, metric, 2023) for loc in UK_NATIONS}
    # Expected order: sort the CSV values, highest first.
    expected_order = sorted(UK_NATIONS, key=lambda loc: expected[loc][0], reverse=True)
    assert list(result.table["location"]) == expected_order
    assert list(result.table["rank"]) == [1, 2, 3, 4]
    for row in result.table.itertuples():
        assert (row.val, row.lower, row.upper) == pytest.approx(expected[row.location], rel=1e-12)


@real_data
@pytest.mark.parametrize("metric", list(CSV_ROWS_FOR_METRIC))
def test_percent_change_matches_csv(csv_values, metric):
    result = percent_change("Prevalence", "United Kingdom", 2000, 2023, metric)
    start = from_csv(csv_values, "Prevalence", "United Kingdom", metric, 2000)
    end = from_csv(csv_values, "Prevalence", "United Kingdom", metric, 2023)
    t = result.table.set_index("item")
    assert (t.loc["Start", "val"], t.loc["Start", "lower"], t.loc["Start", "upper"]) == pytest.approx(start, rel=1e-12)
    assert (t.loc["End", "val"], t.loc["End", "lower"], t.loc["End", "upper"]) == pytest.approx(end, rel=1e-12)
    assert t.loc["Absolute change", "val"] == pytest.approx(end[0] - start[0], rel=1e-12)
    assert t.loc["Percent change", "val"] == pytest.approx((end[0] - start[0]) / start[0] * 100, rel=1e-12)


@real_data
def test_percent_change_scotland_deaths_checked_by_hand():
    # (26.42621138397846 - 33.97275022175829) / 33.97275022175829 * 100 = -22.21...
    result = percent_change("Deaths", "Scotland", 1990, 2023)
    t = result.table.set_index("item")
    assert t.loc["Percent change", "val"] == pytest.approx(-22.21, abs=0.01)


@real_data
def test_percent_change_uk_prevalence_checked_by_hand():
    # Lines 3746 and 5486 of gbd_copd_v1.csv: UK prevalent cases (Number, All ages)
    # 1990: 2,863,074.49   2023: 4,249,689.49
    # change = 1,386,615.00;  1,386,615.00 / 2,863,074.49 * 100 = 48.43
    result = percent_change("Prevalence", "United Kingdom", 1990, 2023, "number")
    t = result.table.set_index("item")
    assert t.loc["Absolute change", "val"] == pytest.approx(1386615.00, abs=1)
    assert t.loc["Percent change", "val"] == pytest.approx(48.43, abs=0.01)


# ====================================================== hand-made data

def make_rows():
    """Places A, B, C; years 2000-2002. Deaths, age-standardised rate:

        A: 100, 120, 150     B: 200, 180, 150     C: 80, 80, 100

    All-ages rate = that + 1000, Number = that + 5000, DALYs = Deaths x 10,
    so a mix-up between metrics or measures gives a visibly wrong answer.
    Every interval is the value -10 / +10.
    """
    std = {"A": [100, 120, 150], "B": [200, 180, 150], "C": [80, 80, 100]}
    offsets = {("Age-standardized", "Rate"): 0, ("All ages", "Rate"): 1000,
               ("All ages", "Number"): 5000}
    rows = []
    for measure, scale in [("Deaths", 1), ("DALYs", 10)]:
        for place, values in std.items():
            for year, v in zip([2000, 2001, 2002], values):
                for (age, metric), offset in offsets.items():
                    val = v * scale + offset
                    rows.append(dict(measure=measure, location=place, sex="Both", age=age,
                                     cause="COPD", metric=metric, year=year,
                                     val=float(val), upper=val + 10.0, lower=val - 10.0))
    return pd.DataFrame(rows)


@pytest.fixture
def small():
    return make_rows()


# ---------------------------------------------------------------- trend

def test_trend_values(small):
    t = trend("Deaths", "A", start_year=2000, end_year=2002, data=small).table
    assert list(t["year"]) == [2000, 2001, 2002]
    assert list(t["val"]) == [100, 120, 150]
    assert list(t["lower"]) == [90, 110, 140]
    assert list(t["upper"]) == [110, 130, 160]


def test_trend_other_metrics_and_measures(small):
    assert list(trend("Deaths", "A", "all-ages rate", data=small).table["val"]) == [1100, 1120, 1150]
    assert list(trend("Deaths", "A", "number", data=small).table["val"]) == [5100, 5120, 5150]
    assert list(trend("DALYs", "A", data=small).table["val"]) == [1000, 1200, 1500]


def test_trend_without_years_uses_whole_range(small):
    assert list(trend("Deaths", "B", data=small).table["year"]) == [2000, 2001, 2002]


def test_trend_single_year(small):
    t = trend("Deaths", "B", start_year=2001, end_year=2001, data=small).table
    assert list(t["val"]) == [180]


def test_trend_number_adds_population_note(small):
    assert has_note(trend("Deaths", "A", "number", data=small), POPULATION_PHRASE)
    assert not has_note(trend("Deaths", "A", data=small), POPULATION_PHRASE)


def test_trend_description(small):
    d = trend("Deaths", "A", start_year=2000, end_year=2002, data=small).description
    assert d == "COPD deaths, age-standardised rate per 100,000: A, 2000-2002"


# ---------------------------------------------------------------- compare

def test_compare_ranks_highest_first(small):
    t = compare("Deaths", ["A", "B", "C"], 2000, data=small).table
    assert list(t["location"]) == ["B", "A", "C"]
    assert list(t["rank"]) == [1, 2, 3]
    assert list(t["val"]) == [200, 100, 80]


def test_compare_ties_share_a_rank(small):
    t = compare("Deaths", ["C", "A", "B"], 2002, data=small).table
    assert list(t["location"]) == ["A", "B", "C"]   # A and B tie on 150
    assert list(t["rank"]) == [1, 1, 3]


def test_compare_uses_requested_metric(small):
    t = compare("Deaths", ["A", "C"], 2001, "number", data=small).table
    assert list(t["val"]) == [5120, 5080]


def test_compare_notes(small):
    assert has_note(compare("Deaths", ["A", "B"], 2000, data=small), RANKING_PHRASE)
    assert has_note(compare("Deaths", ["A", "B"], 2000, "number", data=small), POPULATION_PHRASE)
    assert not has_note(compare("Deaths", ["A", "B"], 2000, data=small), POPULATION_PHRASE)


FAIR_PHRASE = "Age-standardised rates allow comparisons using a common reference"


@pytest.mark.parametrize("metric, expected", [
    ("all-ages rate", True), ("number", True), ("age-standardised rate", False),
])
def test_compare_notes_when_not_age_standardised(small, metric, expected):
    assert has_note(compare("Deaths", ["A", "B"], 2000, metric, data=small),
                    FAIR_PHRASE) is expected


def test_fair_comparison_note_is_only_for_compare(small):
    for metric in ["all-ages rate", "number"]:
        assert not has_note(trend("Deaths", "A", metric, data=small), FAIR_PHRASE)
        assert not has_note(percent_change("Deaths", "A", 2000, 2002, metric, data=small),
                            FAIR_PHRASE)


# ---------------------------------------------------------------- percent_change

def test_percent_change_increase(small):
    t = percent_change("Deaths", "A", 2000, 2002, data=small).table.set_index("item")
    assert t.loc["Start", "val"] == 100 and t.loc["End", "val"] == 150
    assert t.loc["Absolute change", "val"] == 50
    assert t.loc["Percent change", "val"] == 50.0


def test_percent_change_decrease(small):
    t = percent_change("Deaths", "B", 2000, 2002, data=small).table.set_index("item")
    assert t.loc["Percent change", "val"] == -25.0


def test_percent_change_no_change(small):
    t = percent_change("Deaths", "C", 2000, 2001, data=small).table.set_index("item")
    assert t.loc["Percent change", "val"] == 0.0


def test_percent_change_has_no_interval_and_says_why(small):
    result = percent_change("Deaths", "A", 2000, 2002, data=small)
    t = result.table.set_index("item")
    assert math.isnan(t.loc["Percent change", "lower"]) and math.isnan(t.loc["Percent change", "upper"])
    assert (t.loc["Start", "lower"], t.loc["Start", "upper"]) == (90, 110)
    assert has_note(result, NO_INTERVAL_PHRASE)


def test_percent_change_from_zero_is_refused(small):
    small.loc[(small.location == "A") & (small.year == 2000), "val"] = 0.0
    with pytest.raises(AnalysisError, match="zero"):
        percent_change("Deaths", "A", 2000, 2002, data=small)


# ---------------------------------------------------------------- bad requests

@pytest.mark.parametrize("call, message", [
    (lambda d: trend("Asthma", "A", data=d), "Unknown measure 'Asthma'"),
    (lambda d: trend("Deaths", "Z", data=d), "Unknown location"),
    (lambda d: trend("Deaths", "A", "crude", data=d), "Unknown metric 'crude'"),
    (lambda d: trend("Deaths", "A", start_year=1999, data=d), "outside the data"),
    (lambda d: trend("Deaths", "A", end_year=2030, data=d), "outside the data"),
    (lambda d: trend("Deaths", "A", start_year=2002, end_year=2000, data=d), "after end year"),
    (lambda d: trend("Deaths", "A", start_year=2000.5, data=d), "whole number"),
    (lambda d: trend("Deaths", "A", start_year="2000", data=d), "whole number"),
    (lambda d: compare("Asthma", ["A", "B"], 2000, data=d), "Unknown measure"),
    (lambda d: compare("Deaths", ["A", "Y", "Z"], 2000, data=d), "'Y', 'Z'"),
    (lambda d: compare("Deaths", ["A"], 2000, data=d), "at least 2"),
    (lambda d: compare("Deaths", ["A", "B", "A"], 2000, data=d), "more than once"),
    (lambda d: compare("Deaths", "A", 2000, data=d), "list of place names"),
    (lambda d: compare("Deaths", ["A", "B"], 2010, data=d), "outside the data"),
    (lambda d: percent_change("Asthma", "A", 2000, 2002, data=d), "Unknown measure"),
    (lambda d: percent_change("Deaths", "Z", 2000, 2002, data=d), "Unknown location"),
    (lambda d: percent_change("Deaths", "A", 2002, 2000, data=d), "must be earlier"),
    (lambda d: percent_change("Deaths", "A", 2001, 2001, data=d), "must be earlier"),
    (lambda d: percent_change("Deaths", "A", 2000, 2003, data=d), "outside the data"),
])
def test_bad_requests_are_refused(small, call, message):
    with pytest.raises(AnalysisError, match=message):
        call(small)


def test_error_lists_what_is_allowed(small):
    with pytest.raises(AnalysisError, match="Available locations: A, B, C"):
        trend("Deaths", "Z", data=small)


def test_missing_year_inside_range_is_refused(small):
    gap = small[~((small.location == "A") & (small.year == 2001))]
    with pytest.raises(AnalysisError, match="No Deaths data .* for A in 2001"):
        trend("Deaths", "A", start_year=2000, end_year=2002, data=gap)


@real_data
def test_real_data_rejects_unknown_place_and_year():
    with pytest.raises(AnalysisError, match="Unknown location"):
        trend("Deaths", "Scotlnd")
    with pytest.raises(AnalysisError, match=r"outside the data \(1990-2023\)"):
        compare("Deaths", UK_NATIONS, 2024)


# ---------------------------------------------------------------- unit and metric

@pytest.mark.parametrize("measure, metric, unit", [
    ("Deaths", "age-standardised rate", "deaths per 100,000 population (age-standardised)"),
    ("Deaths", "all-ages rate", "deaths per 100,000 population (all ages, not age-standardised)"),
    ("Deaths", "number", "number of deaths"),
    ("DALYs", "age-standardised rate", "DALYs per 100,000 population (age-standardised)"),
    ("DALYs", "number", "number of DALYs"),
])
def test_results_state_their_unit_and_metric(small, measure, metric, unit):
    for result in [trend(measure, "A", metric, data=small),
                   compare(measure, ["A", "B"], 2000, metric, data=small),
                   percent_change(measure, "A", 2000, 2002, metric, data=small)]:
        assert result.unit == unit
        assert result.metric == metric


@real_data
def test_prevalence_unit_on_real_data():
    r = trend("Prevalence", "Wales", "number", 2020, 2023)
    assert r.unit == "number of people living with COPD"


# ====================================================== wording of the code-made notes
# The exact text of each note, typed in by hand. These are the sentences users read,
# so a change to them should be a deliberate edit to this file as well.

EXACT_NOTES = {
    "NUMBER_NOTE": (
        "Counts reflect the size and age structure of the population as well as "
        "age-specific disease burden. Counts are useful for assessing the total burden "
        "and potential service needs. Age-standardised rates help compare populations "
        "after accounting for differences in age structure."),
    "RANKING_NOTE": (
        "Ranks are based on the central estimates. Overlap or non-overlap of the "
        "reported uncertainty intervals is not a formal statistical test of the "
        "difference between estimates."),
    "FAIR_COMPARISON_NOTE": (
        "These figures are not age-standardised. Differences between places may "
        "partly reflect differences in their population age structures. "
        "Age-standardised rates allow comparisons using a common reference "
        "population age structure."),
    "PERCENT_CHANGE_NOTE": (
        "Absolute and percentage changes are calculated using the original, "
        "unrounded estimates. Calculations using the displayed rounded values may "
        "therefore differ slightly.\n\n"
        "An uncertainty interval for the change cannot be reliably derived from the "
        "separate published uncertainty intervals alone. The information required to "
        "quantify uncertainty in the change is not included in this data extract."),
}
CRUDE_PHRASE = "Changes in the population's age structure over time may contribute"


@pytest.mark.parametrize("name", sorted(EXACT_NOTES))
def test_note_text_is_exactly_as_agreed(name):
    import briefing.analyses as analyses
    assert getattr(analyses, name) == EXACT_NOTES[name]


def test_notes_never_claim_significance_or_meaningfulness(small):
    import briefing.analyses as analyses
    for name in ["UNCERTAINTY_NOTE", "NUMBER_NOTE", "RANKING_NOTE",
                 "FAIR_COMPARISON_NOTE", "PERCENT_CHANGE_NOTE", "CRUDE_TREND_NOTE"]:
        text = getattr(analyses, name).lower()
        assert "significan" not in text.replace("not a formal statistical test", "")
        assert "meaningful" not in text


@pytest.mark.parametrize("metric, expected", [
    ("all-ages rate", True), ("age-standardised rate", False), ("number", False),
])
def test_all_ages_rate_trend_and_percent_change_carry_the_crude_rate_caveat(
        small, metric, expected):
    assert has_note(trend("Deaths", "A", metric, data=small), CRUDE_PHRASE) is expected
    assert has_note(percent_change("Deaths", "A", 2000, 2002, metric, data=small),
                    CRUDE_PHRASE) is expected


def test_single_year_all_ages_lookup_has_no_over_time_caveat(small):
    r = trend("Deaths", "A", "all-ages rate", start_year=2001, end_year=2001, data=small)
    assert not has_note(r, CRUDE_PHRASE)


def test_percent_change_still_uses_unrounded_values():
    # Values chosen so that rounding to one decimal place first would give a
    # different percentage: 100.04 -> 100.0 and 100.06 -> 100.1 would give +0.1%,
    # but the unrounded change is about +0.02%.
    rows = make_rows()
    is_a = ((rows["measure"] == "Deaths") & (rows["location"] == "A")
            & (rows["age"] == "Age-standardized"))
    rows.loc[is_a & (rows["year"] == 2000), "val"] = 100.04
    rows.loc[is_a & (rows["year"] == 2001), "val"] = 100.06
    small_rows = rows
    t = percent_change("Deaths", "A", 2000, 2001, data=small_rows).table.set_index("item")
    assert t.loc["Percent change", "val"] == pytest.approx(0.02 / 100.04 * 100, abs=1e-9)
    assert t.loc["Absolute change", "val"] == pytest.approx(0.02, abs=1e-9)
