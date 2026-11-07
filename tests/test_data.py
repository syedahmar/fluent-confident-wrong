"""Tests for briefing/data.py (loading the GBD extract)."""

import pandas as pd
import pytest

from briefing.data import COLUMNS, DataFileError, load, load_info

# A tiny, hand-made extract covering every value load() checks for.
ROWS = [
    # measure, location, sex, age, cause, metric, year, val, upper, lower
    ("Deaths", "Scotland", "Both", "All ages", "COPD", "Number", 2023, 100.0, 110.0, 90.0),
    ("Deaths", "Scotland", "Both", "Age-standardized", "COPD", "Rate", 2023, 30.0, 33.0, 27.0),
    ("DALYs (Disability-Adjusted Life Years)", "Scotland", "Both", "All ages", "COPD", "Rate", 2023, 500.0, 550.0, 450.0),
    ("Prevalence", "Scotland", "Both", "All ages", "COPD", "Number", 2023, 9000.0, 9500.0, 8500.0),
]


def write_csv(tmp_path, columns, rows=ROWS, extra=None):
    df = pd.DataFrame(rows, columns=columns)
    for name, value in (extra or {}).items():
        df[name] = value
    path = tmp_path / "extract.csv"
    df.to_csv(path, index=False)
    return path


NAME_STYLE = [f"{c}_name" if c in ("measure", "location", "sex", "age", "cause", "metric") else c
              for c in COLUMNS]


def test_accepts_short_column_names(tmp_path):
    df = load(write_csv(tmp_path, COLUMNS))
    assert list(df.columns) == COLUMNS
    assert len(df) == 4


def test_accepts_name_suffix_columns_and_drops_extras(tmp_path):
    path = write_csv(tmp_path, NAME_STYLE, extra={"measure_id": 1, "population_group_name": "All Population"})
    df = load(path)
    assert list(df.columns) == COLUMNS


def test_values_are_unchanged(tmp_path):
    df = load(write_csv(tmp_path, COLUMNS))
    row = df.iloc[0]
    assert (row["location"], row["year"], row["val"], row["upper"], row["lower"]) == ("Scotland", 2023, 100.0, 110.0, 90.0)


def test_shortens_dalys_label(tmp_path):
    df = load(write_csv(tmp_path, COLUMNS))
    assert set(df["measure"]) == {"Deaths", "DALYs", "Prevalence"}


def test_missing_file_gives_clear_error(tmp_path):
    with pytest.raises(DataFileError, match="not found"):
        load(tmp_path / "nope.csv")


def test_missing_column_is_named_in_error(tmp_path):
    rows = [r[:-1] for r in ROWS]  # drop "lower"
    with pytest.raises(DataFileError, match="lower"):
        load(write_csv(tmp_path, COLUMNS[:-1], rows))


def test_both_namings_of_one_column_is_an_error(tmp_path):
    path = write_csv(tmp_path, COLUMNS, extra={"measure_name": "Deaths"})
    with pytest.raises(DataFileError, match="both"):
        load(path)


def test_missing_expected_measure_is_named_in_error(tmp_path):
    rows = [r for r in ROWS if r[0] != "Prevalence"]
    with pytest.raises(DataFileError, match="Prevalence"):
        load(write_csv(tmp_path, COLUMNS, rows))


def test_blank_value_is_an_error(tmp_path):
    rows = [ROWS[0][:7] + (None,) + ROWS[0][8:]] + ROWS[1:]
    with pytest.raises(DataFileError, match="val"):
        load(write_csv(tmp_path, COLUMNS, rows))


@pytest.mark.usefixtures("require_data_file")  # fails clearly if the file is missing
def test_real_file_loads():
    df = load()
    assert list(df.columns) == COLUMNS
    assert len(df) == 5508
    assert set(df["measure"]) == {"Deaths", "DALYs", "Prevalence"}
    assert df["year"].min() == 1990 and df["year"].max() == 2023


# ---------------------------------------------------------------- load_info

def test_load_info_reads_fields(tmp_path):
    path = tmp_path / "info.json"
    path.write_text('{"source": "Somewhere", "synthetic": true}', encoding="utf-8")
    assert load_info(path) == {"source": "Somewhere", "synthetic": True}


def test_load_info_missing_file_returns_none(tmp_path):
    assert load_info(tmp_path / "nope.json") is None


def test_load_info_bad_json_gives_clear_error(tmp_path):
    path = tmp_path / "info.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(DataFileError, match="not valid JSON"):
        load_info(path)


def test_real_info_says_gbd_2023_and_not_synthetic():
    info = load_info()
    assert info["gbd_round"] == "GBD 2023"
    assert info["synthetic"] is False
