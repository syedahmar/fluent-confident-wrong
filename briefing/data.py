"""Load the GBD COPD extract into a tidy table.

This module only reads and checks the data. It does no analysis.
"""

import json
from pathlib import Path

import pandas as pd

# The project's data file: <project folder>/data/gbd_copd_v1.csv
DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "gbd_copd_v1.csv"

# Its description (source, version, whether it is synthetic): same name, .json
INFO_PATH = DATA_PATH.with_suffix(".json")

# The columns the rest of the app relies on, in this order.
COLUMNS = ["measure", "location", "sex", "age", "cause", "metric",
           "year", "val", "upper", "lower"]

# Columns that a GBD download may name with a "_name" suffix
# (e.g. "measure_name" instead of "measure").
NAMED_COLUMNS = ["measure", "location", "sex", "age", "cause", "metric"]

# Values that must appear in the file for the app to work.
EXPECTED_VALUES = {
    "measure": {"Deaths", "DALYs", "Prevalence"},
    "metric": {"Number", "Rate"},
    "age": {"All ages", "Age-standardized"},
    "sex": {"Both"},
}

# Long labels used by some downloads, shortened to the names the app uses.
MEASURE_LABELS = {"DALYs (Disability-Adjusted Life Years)": "DALYs"}


class DataFileError(ValueError):
    """The data file is missing, or does not have the expected structure."""


def load(path=DATA_PATH):
    """Read the GBD COPD CSV and return a table with just the expected columns.

    Accepts either column naming ("measure" or "measure_name", and so on).
    Raises DataFileError with a plain-English message if the file is missing
    or anything expected is absent.
    """
    path = Path(path)
    if not path.exists():
        raise DataFileError(f"Data file not found: {path}")

    raw = pd.read_csv(path)

    # Work out which column in the file supplies each expected column.
    source = {}
    missing = []
    for col in COLUMNS:
        options = [col, f"{col}_name"] if col in NAMED_COLUMNS else [col]
        found = [name for name in options if name in raw.columns]
        if len(found) == 0:
            missing.append(" or ".join(options))
        elif len(found) > 1:
            raise DataFileError(
                f"{path.name} has both {found[0]!r} and {found[1]!r} columns; "
                f"cannot tell which one to use."
            )
        else:
            source[col] = found[0]
    if missing:
        raise DataFileError(
            f"{path.name} is missing expected column(s): {', '.join(missing)}. "
            f"Columns found: {', '.join(raw.columns)}"
        )

    df = raw[[source[col] for col in COLUMNS]].copy()
    df.columns = COLUMNS

    # Numbers must be numbers, with nothing missing.
    for col in ["year", "val", "upper", "lower"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    empty = [col for col in COLUMNS if df[col].isna().any()]
    if empty:
        raise DataFileError(
            f"{path.name} has blank or non-numeric values in column(s): "
            f"{', '.join(empty)}"
        )
    df["year"] = df["year"].astype(int)

    df["measure"] = df["measure"].replace(MEASURE_LABELS)

    # Check the measures, metrics, ages and sex the app needs are all present.
    problems = []
    for col, expected in EXPECTED_VALUES.items():
        absent = expected - set(df[col])
        if absent:
            problems.append(f"{col}: {', '.join(sorted(absent))}")
    if problems:
        raise DataFileError(
            f"{path.name} is missing expected value(s) - " + "; ".join(problems)
        )

    return df


def load_info(path=INFO_PATH):
    """Read the data file's description: source, version, and whether it is synthetic.

    Returns None if the description file does not exist, so the app can warn
    that it cannot confirm where the data came from.
    """
    path = Path(path)
    if not path.exists():
        return None
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise DataFileError(f"{path.name} is not valid JSON: {e}") from e
    if not isinstance(info, dict):
        raise DataFileError(f"{path.name} should contain a set of named fields.")
    return info
