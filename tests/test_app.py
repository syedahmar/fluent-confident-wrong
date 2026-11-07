"""Tests for app.py, run in memory with Streamlit's own test tool (no browser)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import briefing.data

APP = str(Path(__file__).resolve().parent.parent / "app.py")

pytestmark = pytest.mark.usefixtures("require_data_file")


def run_app():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def all_text(elements):
    return " ".join(e.value for e in elements)


def test_explore_tab_shows_chart_for_default_choices():
    at = run_app()
    assert len(at.get("plotly_chart")) == 1
    assert "lower and upper are the 95% uncertainty interval" in all_text(at.caption)


def test_age_standardised_caption_shown_only_for_that_metric():
    at = run_app()
    assert "adjust for differences in age structure" in all_text(at.caption)
    at.selectbox[1].set_value("number").run()
    assert "adjust for differences in age structure" not in all_text(at.caption)


def test_no_location_chosen_asks_for_one():
    at = run_app()
    at.multiselect[0].set_value([]).run()
    assert len(at.get("plotly_chart")) == 0
    assert "Choose at least one location" in all_text(at.info)


def test_ask_button_says_not_built_yet():
    at = run_app()
    at.text_area[0].input("How many COPD deaths in Scotland?")
    at.button[0].click().run()
    assert "Not built yet" in all_text(at.info)


def test_footer_shows_source_version_and_years():
    at = run_app()
    footer = all_text(at.caption)
    assert "IHME Global Burden of Disease Study" in footer
    assert "GBD 2023, v1" in footer
    assert "1990–2023" in footer
    assert "Global Burden of Disease Collaborative Network" in footer
    assert len(at.error) == 0 and len(at.warning) == 0


def test_footer_warns_clearly_if_data_is_synthetic(monkeypatch):
    monkeypatch.setattr(briefing.data, "load_info",
                        lambda: {"source": "Made up", "synthetic": True})
    at = run_app()
    assert "SYNTHETIC DATA" in all_text(at.error)


def test_footer_warns_if_synthetic_flag_is_missing(monkeypatch):
    monkeypatch.setattr(briefing.data, "load_info", lambda: {"source": "Somewhere"})
    at = run_app()
    assert "SYNTHETIC DATA" in all_text(at.error)


def test_footer_warns_if_description_file_is_missing(monkeypatch):
    monkeypatch.setattr(briefing.data, "load_info", lambda: None)
    at = run_app()
    assert "provenance not recorded" in all_text(at.warning)
