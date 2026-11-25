"""The approved analyses. These are the only calculations the app can run.

The language model only chooses one of these functions and its settings.
Every number shown to the user is calculated here.
"""

from dataclasses import dataclass, field
from functools import lru_cache
from numbers import Integral

import pandas as pd

from briefing.data import load

# The three metric choices, and the (age, metric) rows each one uses.
METRICS = {
    "age-standardised rate": ("Age-standardized", "Rate"),
    "all-ages rate": ("All ages", "Rate"),
    "number": ("All ages", "Number"),
}
DEFAULT_METRIC = "age-standardised rate"

METRIC_LABELS = {
    "age-standardised rate": "age-standardised rate per 100,000",
    "all-ages rate": "all-ages rate per 100,000",
    "number": "number",
}
MEASURE_LABELS = {"Deaths": "deaths", "DALYs": "DALYs", "Prevalence": "prevalence"}

UNCERTAINTY_NOTE = (
    "lower and upper are the 95% uncertainty interval published by GBD."
)
NUMBER_NOTE = (
    "Counts reflect the size and age structure of the population as well as "
    "age-specific disease burden. Counts are useful for assessing the total burden "
    "and potential service needs. Age-standardised rates help compare populations "
    "after accounting for differences in age structure."
)
RANKING_NOTE = (
    "Ranks are based on the central estimates. Overlap or non-overlap of the "
    "reported uncertainty intervals is not a formal statistical test of the "
    "difference between estimates."
)
FAIR_COMPARISON_NOTE = (
    "These figures are not age-standardised. Differences between places may "
    "partly reflect differences in their population age structures. "
    "Age-standardised rates allow comparisons using a common reference "
    "population age structure."
)
PERCENT_CHANGE_NOTE = (
    "Absolute and percentage changes are calculated using the original, "
    "unrounded estimates. Calculations using the displayed rounded values may "
    "therefore differ slightly.\n\n"
    "An uncertainty interval for the change cannot be reliably derived from the "
    "separate published uncertainty intervals alone. The information required to "
    "quantify uncertainty in the change is not included in this data extract."
)
CRUDE_TREND_NOTE = (
    "These figures are all-ages rates, not age-standardised. Changes in the "
    "population's age structure over time may contribute to changes in these "
    "rates."
)


class AnalysisError(ValueError):
    """The request asked for something the data or the analysis cannot provide."""


@dataclass(frozen=True)
class Result:
    """What an analysis returns: the numbers, a description, and caveats to show."""
    table: pd.DataFrame
    description: str
    notes: tuple = field(default_factory=tuple)
    unit: str = ""      # e.g. "deaths per 100,000 population (age-standardised)"
    metric: str = ""    # one of METRICS, e.g. "age-standardised rate"


@lru_cache(maxsize=1)
def _default_data():
    return load()


# ---------------------------------------------------------------- checks

def _check_measure(data, measure):
    allowed = sorted(data["measure"].unique())
    if measure not in allowed:
        raise AnalysisError(
            f"Unknown measure {measure!r}. Available measures: {', '.join(allowed)}."
        )


def _check_metric(metric):
    if metric not in METRICS:
        raise AnalysisError(
            f"Unknown metric {metric!r}. Available metrics: {', '.join(METRICS)}."
        )


def _check_locations(data, locations):
    allowed = sorted(data["location"].unique())
    unknown = [loc for loc in locations if loc not in allowed]
    if unknown:
        names = ", ".join(repr(loc) for loc in unknown)
        raise AnalysisError(
            f"Unknown location(s): {names}. Available locations: {', '.join(allowed)}."
        )


def _check_year(data, year, label="Year"):
    if isinstance(year, bool) or not isinstance(year, Integral):
        raise AnalysisError(f"{label} must be a whole number, not {year!r}.")
    first, last = int(data["year"].min()), int(data["year"].max())
    if not first <= year <= last:
        raise AnalysisError(f"{label} {year} is outside the data ({first}-{last}).")


def _select(data, measure, metric, locations, years):
    """Return exactly one row per (location, year), or stop with a clear error."""
    age, metric_name = METRICS[metric]
    rows = data[
        (data["measure"] == measure)
        & (data["sex"] == "Both")
        & (data["age"] == age)
        & (data["metric"] == metric_name)
        & data["location"].isin(locations)
        & data["year"].isin(years)
    ]
    for location in locations:
        for year in years:
            n = int(((rows["location"] == location) & (rows["year"] == year)).sum())
            if n == 0:
                raise AnalysisError(
                    f"No {measure} data ({metric}) for {location} in {year}."
                )
            if n > 1:
                raise AnalysisError(
                    f"More than one {measure} row ({metric}) for {location} in "
                    f"{year}; the data file needs checking."
                )
    return rows


UNIT_NOUNS = {"Deaths": "deaths", "DALYs": "DALYs",
              "Prevalence": "people living with COPD"}


def unit_for(measure, metric):
    """The unit of the values, in words."""
    noun = UNIT_NOUNS.get(measure, measure)
    if metric == "number":
        return f"number of {noun}"
    kind = "age-standardised" if metric == "age-standardised rate" else "all ages, not age-standardised"
    return f"{noun} per 100,000 population ({kind})"


def _describe(measure, metric, where, when):
    what = MEASURE_LABELS.get(measure, measure)
    return f"COPD {what}, {METRIC_LABELS[metric]}: {where}, {when}"


# ---------------------------------------------------------------- analyses

def trend(measure, location, metric=DEFAULT_METRIC, start_year=None,
          end_year=None, *, data=None):
    """Yearly values, with uncertainty intervals, for one place.

    If start_year or end_year is left out, the first or last year in the data is used.
    """
    data = _default_data() if data is None else data
    _check_measure(data, measure)
    _check_metric(metric)
    _check_locations(data, [location])
    if start_year is None:
        start_year = int(data["year"].min())
    if end_year is None:
        end_year = int(data["year"].max())
    _check_year(data, start_year, "Start year")
    _check_year(data, end_year, "End year")
    if start_year > end_year:
        raise AnalysisError(
            f"Start year {start_year} is after end year {end_year}."
        )

    years = list(range(start_year, end_year + 1))
    rows = _select(data, measure, metric, [location], years)
    table = (rows[["year", "val", "lower", "upper"]]
             .sort_values("year").reset_index(drop=True))

    notes = [UNCERTAINTY_NOTE]
    if metric == "all-ages rate" and start_year != end_year:
        notes.append(CRUDE_TREND_NOTE)
    if metric == "number":
        notes.append(NUMBER_NOTE)
    when = str(start_year) if start_year == end_year else f"{start_year}-{end_year}"
    return Result(table, _describe(measure, metric, location, when), tuple(notes),
                  unit=unit_for(measure, metric), metric=metric)


def compare(measure, locations, year, metric=DEFAULT_METRIC, *, data=None):
    """Values for several places in one year, ranked (rank 1 = highest)."""
    data = _default_data() if data is None else data
    if isinstance(locations, str) or not isinstance(locations, (list, tuple)):
        raise AnalysisError("locations must be a list of place names.")
    _check_measure(data, measure)
    _check_metric(metric)
    if len(locations) < 2:
        raise AnalysisError("Compare needs at least 2 locations.")
    duplicates = sorted({loc for loc in locations if locations.count(loc) > 1})
    if duplicates:
        raise AnalysisError(f"Location(s) listed more than once: {', '.join(duplicates)}.")
    _check_locations(data, locations)
    _check_year(data, year)

    rows = _select(data, measure, metric, list(locations), [year])
    table = rows[["location", "val", "lower", "upper"]].copy()
    table.insert(0, "rank", table["val"].rank(ascending=False, method="min").astype(int))
    table = table.sort_values(["rank", "location"]).reset_index(drop=True)

    notes = [UNCERTAINTY_NOTE, RANKING_NOTE]
    if metric != "age-standardised rate":
        notes.append(FAIR_COMPARISON_NOTE)
    if metric == "number":
        notes.append(NUMBER_NOTE)
    where = ", ".join(locations)
    return Result(table, _describe(measure, metric, where, str(year)), tuple(notes),
                  unit=unit_for(measure, metric), metric=metric)


def percent_change(measure, location, start_year, end_year,
                   metric=DEFAULT_METRIC, *, data=None):
    """Change between two years for one place, as a number and a percentage."""
    data = _default_data() if data is None else data
    _check_measure(data, measure)
    _check_metric(metric)
    _check_locations(data, [location])
    _check_year(data, start_year, "Start year")
    _check_year(data, end_year, "End year")
    if start_year >= end_year:
        raise AnalysisError(
            f"Start year ({start_year}) must be earlier than end year ({end_year})."
        )

    rows = _select(data, measure, metric, [location], [start_year, end_year])
    start = rows[rows["year"] == start_year].iloc[0]
    end = rows[rows["year"] == end_year].iloc[0]
    if start["val"] == 0:
        raise AnalysisError(
            f"Percent change cannot be calculated: the {start_year} value is zero."
        )

    change = end["val"] - start["val"]
    percent = change / start["val"] * 100
    nan = float("nan")
    table = pd.DataFrame({
        "item": ["Start", "End", "Absolute change", "Percent change"],
        "year": pd.array([start_year, end_year, None, None], dtype="Int64"),
        "val": [start["val"], end["val"], change, percent],
        "lower": [start["lower"], end["lower"], nan, nan],
        "upper": [start["upper"], end["upper"], nan, nan],
    })

    notes = [UNCERTAINTY_NOTE, PERCENT_CHANGE_NOTE]
    if metric == "all-ages rate":
        notes.append(CRUDE_TREND_NOTE)
    if metric == "number":
        notes.append(NUMBER_NOTE)
    when = f"change from {start_year} to {end_year}"
    return Result(table, _describe(measure, metric, location, when), tuple(notes),
                  unit=unit_for(measure, metric), metric=metric)
