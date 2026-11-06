"""Shared test setup. pytest loads this file automatically."""

import pytest

import briefing.data


@pytest.fixture(scope="session")
def require_data_file():
    """Stop real-data tests with a clear message if the data file is missing.

    These tests must never be silently skipped: a missing file would otherwise
    let the whole suite "pass" without checking a single real value.
    """
    path = briefing.data.DATA_PATH
    if not path.exists():
        pytest.fail(
            f"Real data file is missing: {path}\n"
            f"The real-data tests need it. Put the GBD extract back at "
            f"data/gbd_copd_v1.csv (see data/README.md for its checksum).",
            pytrace=False,
        )
    return path
