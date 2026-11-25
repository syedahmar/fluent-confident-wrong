"""Tests for app.py, run in memory with Streamlit's own test tool (no browser)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import briefing.data
import briefing.router
import briefing.writer
from briefing.llm import (
    ClaudeFailedError, ClaudeNotFoundError, ClaudeNotLoggedInError, LLMError,
)

APP = str(Path(__file__).resolve().parents[2] / "app.py")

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


# ================================================= the "Ask a question" tab
# A fake model stands in for Claude. The real router still checks its forms.

EMPTY = dict(measure=None, metric=None, location=None, locations=None,
             start_year=None, end_year=None, year=None)


def model_form(action, analysis=None, assumptions=(), refusal_reason=None,
               explanation="", clarification_question=None,
               clarification_options=None, **parameters):
    return {"action": action, "analysis": analysis, "parameters": {**EMPTY, **parameters},
            "assumptions": list(assumptions), "refusal_reason": refusal_reason,
            "explanation": explanation, "clarification_question": clarification_question,
            "clarification_options": clarification_options}


TREND_FORM = model_form(
    "run_analysis", "trend", measure="Deaths", location="Scotland", start_year=2000,
    assumptions=["'how has it changed' taken as a yearly trend"],
    explanation="A yearly trend of COPD deaths in Scotland since 2000.")
FORECAST_FORM = model_form(
    "refuse", refusal_reason="forecast",
    explanation="This asks about 2030; a trend of UK deaths up to 2023 could be run instead.")
CLARIFY_FORM = model_form(
    "clarify", clarification_question="Which measure of COPD burden do you mean?",
    clarification_options=["Deaths", "DALYs", "Prevalence"],
    explanation="The measure is not stated.")
WALES_DALYS_FORM = model_form(
    "run_analysis", "trend", measure="DALYs", location="Wales",
    assumptions=["'burden' taken as DALYs, as chosen"])


class FakeModel:
    """Returns the given replies in turn; an exception in the list is raised instead."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def __call__(self, prompt, schema, system_prompt=None):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def fake_model(monkeypatch):
    def install(*replies):
        fake = FakeModel(*replies)
        monkeypatch.setattr(briefing.router, "ask_structured", fake)
        return fake
    return install


SAFE_BRIEFING = ("This shows COPD figures per 100,000 population with their 95% "
                 "uncertainty intervals.")


class FakeWriter:
    def __init__(self, reply=SAFE_BRIEFING):
        self.reply, self.prompts = reply, []

    def __call__(self, prompt, system_prompt=None):
        self.prompts.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture(autouse=True)
def fake_writer(monkeypatch):
    """Every app test gets a fake briefing writer unless it installs its own."""
    fake = FakeWriter()
    monkeypatch.setattr(briefing.writer, "ask_text", fake)
    return fake


def ask(at, question):
    at.text_area(key="question_text").input(question)
    at.button(key="ask").click().run()
    assert not at.exception, at.exception
    return at


def charts(at):
    return at.get("plotly_chart")   # the Explore tab always has 1; the Ask tab adds 1


def result_table(at):
    return at.dataframe[-1].value   # the Ask tab's result table is the last one


def test_chosen_analysis_shows_form_and_runs_it(fake_model):
    fake = fake_model(TREND_FORM)
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    assert "How has the COPD death rate in Scotland changed since 2000?" in fake.prompts[0]
    assert "Claude chose an analysis: **Trend over time**" in all_text(at.success)
    assert any(e.label == "The filled-in form and assumptions" for e in at.expander)
    form_table = at.table[0].value
    assert form_table.loc["Measure", "Value"] == "Deaths"
    assert form_table.loc["Location", "Value"] == "Scotland"
    assert form_table.loc["Years", "Value"] == "2000 to 2023"
    assert form_table.loc["Metric", "Value"] == "Age-standardised rate per 100,000"
    shown = all_text(at.markdown)
    assert "'how has it changed' taken as a yearly trend" in shown          # model's
    assert "End year not stated: used 2023, the latest year in the data." in shown  # code's

    # The analysis ran: a chart and a table of yearly values.
    assert len(charts(at)) == 2
    table = result_table(at)
    assert list(table["Year"]) == [str(y) for y in range(2000, 2024)]
    # Line 1726 of gbd_copd_v1.csv: 2023 = 26.426..., interval 23.609... to 29.571...
    last = table.iloc[-1]
    assert (last["Value"], last["Lower (95% UI)"], last["Upper (95% UI)"]) == ("26.4", "23.6", "29.6")
    assert "lower and upper are the 95% uncertainty interval" in all_text(at.caption)
    assert "adjust for differences in age structure" in all_text(at.caption)


COMPARE_FORM = model_form(
    "run_analysis", "compare", measure="Deaths",
    locations=["England", "Scotland", "Wales", "Northern Ireland"], year=2023)
PERCENT_FORM = model_form(
    "run_analysis", "percent_change", measure="Deaths", location="Scotland",
    start_year=1990, end_year=2023)


def test_compare_runs_and_shows_ranked_table(fake_model):
    fake_model(COMPARE_FORM)
    at = ask(run_app(), "Compare COPD death rates across the UK nations")
    assert len(charts(at)) == 2
    table = result_table(at)
    assert list(table["Rank"]) == ["1", "2", "3", "4"]
    assert sorted(table["Location"]) == sorted(["England", "Scotland", "Wales", "Northern Ireland"])
    assert "not a formal statistical test of the difference between estimates" in all_text(at.caption)


def test_percent_change_runs_and_shows_headline(fake_model):
    fake_model(PERCENT_FORM)
    at = ask(run_app(), "By how much did the COPD death rate in Scotland change from 1990 to 2023?")
    # Lines 34 and 1726 of the CSV: 33.97... -> 26.43..., worked out by hand as -22.21%.
    assert ("**-22.2%** from 1990 to 2023 (from 34.0 to 26.4 per 100,000)."
            in all_text(at.markdown))
    table = result_table(at).set_index("Item")
    assert table.loc["Percent change", "Value"] == "-22.2%"
    assert table.loc["Percent change", "Lower (95% UI)"] == "—"
    assert "cannot be reliably derived from the separate published uncertainty intervals" in all_text(at.caption)
    assert len(charts(at)) == 2


def test_india_refused_by_claude_is_shown_as_refusal(fake_model):
    fake_model(model_form("refuse", refusal_reason="outside_data",
                          explanation="India isn't one of the available locations."))
    at = ask(run_app(), "How many COPD deaths were there in India in 2020?")
    assert "isn't in the data" in all_text(at.warning)
    assert "India isn't one of the available locations." in all_text(at.markdown)
    assert len(charts(at)) == 1


def test_india_slipped_into_the_form_is_caught_by_the_validator(fake_model):
    # Belt and braces: even if a form named India, the validator refuses it.
    fake_model(model_form("run_analysis", "trend", measure="Deaths", location="India"))
    at = ask(run_app(), "COPD deaths in India")
    assert "did not pass the checks, so nothing was run" in all_text(at.warning)
    assert "Missing or unknown location 'India'" in all_text(at.markdown)
    assert len(charts(at)) == 1


def test_refusal_shows_reason_and_suggested_alternative(fake_model):
    fake_model(FORECAST_FORM)
    at = ask(run_app(), "Will COPD deaths in the UK rise by 2030?")
    warning = all_text(at.warning)
    assert "Claude declined to run an analysis" in warning
    assert "forecast or prediction" in warning and "1990–2023" in warning
    assert "a trend of UK deaths up to 2023 could be run instead" in all_text(at.markdown)


def test_clarify_shows_one_button_per_option_and_reasks_with_choice(fake_model):
    fake = fake_model(CLARIFY_FORM, WALES_DALYS_FORM)
    at = ask(run_app(), "What is the COPD burden in Wales?")
    assert "Which measure of COPD burden do you mean?" in all_text(at.info)
    assert [at.button(key=f"clarify_{i}").label for i in range(3)] == ["Deaths", "DALYs", "Prevalence"]

    at.button(key="clarify_1").click().run()
    assert not at.exception
    assert fake.prompts[1] == ("<question>\nWhat is the COPD burden in Wales?\n"
                               "Clarification: DALYs\n</question>")
    assert "Claude chose an analysis: **Trend over time**" in all_text(at.success)
    assert at.table[0].value.loc["Measure", "Value"] == "DALYs"


def test_clarify_buttons_still_work_after_the_page_reruns(fake_model):
    fake = fake_model(CLARIFY_FORM, WALES_DALYS_FORM)
    at = ask(run_app(), "What is the COPD burden in Wales?")
    # Unrelated reruns: one plain, one from using a control in the Explore tab.
    at.run()
    at.checkbox[0].uncheck().run()
    assert "Which measure of COPD burden do you mean?" in all_text(at.info)
    assert len(fake.prompts) == 1   # reruns did not ask Claude again

    at.button(key="clarify_1").click().run()
    assert len(fake.prompts) == 2
    assert "Clarification: DALYs" in fake.prompts[1]
    assert "Claude chose an analysis" in all_text(at.success)


def test_result_stays_on_screen_after_reruns_without_asking_again(fake_model):
    fake = fake_model(TREND_FORM)
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    at.run()
    assert "Claude chose an analysis" in all_text(at.success)
    assert len(fake.prompts) == 1


@pytest.mark.parametrize("problem", [
    ClaudeNotFoundError("Claude Code (the `claude` command) was not found. Install Claude Code."),
    ClaudeNotLoggedInError("Claude Code is not logged in. Open a terminal, run `claude`, type /login."),
    ClaudeFailedError("Claude Code did not reply within 120 seconds."),
    LLMError("ANTHROPIC_API_KEY is set. Remove the ANTHROPIC_API_KEY environment variable."),
])
def test_problems_reaching_claude_show_plain_message_not_a_crash(fake_model, problem):
    fake_model(problem)
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    assert f"**Could not ask Claude.** {problem}" in all_text(at.error)


def test_unacceptable_form_is_not_run_or_guessed(fake_model):
    fake_model(model_form("run_analysis", "trend", measure="Deaths"))   # no location
    at = ask(run_app(), "How has the COPD death rate changed?")
    assert "did not pass the checks, so nothing was run" in all_text(at.warning)
    assert "Missing or unknown location None" in all_text(at.markdown)
    assert len(at.success) == 0
    assert len(charts(at)) == 1


def test_empty_question_does_not_ask_claude(fake_model):
    fake = fake_model()
    at = ask(run_app(), "   ")
    assert "Please type a question first." in all_text(at.info)
    assert fake.prompts == []


def test_long_explanation_is_trimmed_for_display(fake_model):
    long_form = {**TREND_FORM, "explanation": "This is a long explanation. " * 30}
    fake_model(long_form)
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    caption = next(c.value for c in at.caption if c.value.startswith("This is a long"))
    assert caption.endswith("…") and len(caption) <= 301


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


# ================================================= the written briefing

def element_types_in_ask_tab(at):
    """Element types in the Ask tab, in the order they appear on the page."""
    order = []

    def walk(node):
        children = getattr(node, "children", None)
        if children:
            for key in sorted(children):
                walk(children[key])
        else:
            order.append((node.type, getattr(node, "value", None)))

    walk(at.tabs[1])
    return order


BRIEFING = ("The age-standardised COPD death rate in Scotland fell to 26.4 deaths per 100,000 "
            "population in 2023 (95% uncertainty interval 23.6 to 29.6).")


def test_briefing_is_shown_above_the_chart(fake_model, fake_writer):
    fake_model(TREND_FORM)
    fake_writer.reply = BRIEFING
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    order = element_types_in_ask_tab(at)
    briefing_at = next(i for i, (t, v) in enumerate(order) if t == "markdown" and v == BRIEFING)
    chart_at = next(i for i, (t, v) in enumerate(order) if t == "plotly_chart")
    assert briefing_at < chart_at
    caption = all_text(at.caption)
    assert ("This briefing was generated by Claude using the calculated results, "
            "assumptions and accompanying notes." in caption)
    assert ("Automated checks examine selected properties of the briefing but do not "
            "guarantee its correctness." in caption)
    assert "Review the results and assumptions below." in caption
    assert "Every number in it was checked" not in caption


def test_writer_is_sent_only_the_computed_result(fake_model, fake_writer):
    fake_model(TREND_FORM)
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    [prompt] = fake_writer.prompts
    assert "Unit: deaths per 100,000 population (age-standardised)" in prompt
    assert "2023,26.4,23.6,29.6" in prompt                        # rounded table row
    assert "End year not stated: used 2023" in prompt              # assumptions
    assert "95% uncertainty interval published by GBD" in prompt   # notes
    assert "26.426" not in prompt and "England" not in prompt      # no raw data
    assert "How has the COPD death rate" not in prompt             # not even the question


def test_briefing_with_invented_number_is_withheld(fake_model, fake_writer):
    fake_model(TREND_FORM)
    fake_writer.reply = BRIEFING.replace("26.4", "26.5")
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    assert "No written briefing this time (The briefing contained numbers that are not " \
           "in the result table: 26.5)" in all_text(at.caption)
    assert not any(BRIEFING.replace("26.4", "26.5") in m.value for m in at.markdown)
    assert len(charts(at)) == 2   # chart and table still shown


def test_briefing_problem_reaching_claude_leaves_results_in_place(fake_model, fake_writer):
    fake_model(TREND_FORM)
    fake_writer.reply = ClaudeFailedError("Claude Code did not reply within 120 seconds.")
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    assert "No written briefing this time (Claude Code did not reply within 120 seconds.)" \
        in all_text(at.caption)
    assert len(charts(at)) == 2


def test_briefing_is_not_rewritten_on_reruns(fake_model, fake_writer):
    fake_model(TREND_FORM)
    fake_writer.reply = BRIEFING
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    at.run()
    at.checkbox[0].uncheck().run()
    assert len(fake_writer.prompts) == 1
    assert BRIEFING in all_text(at.markdown)


def test_no_briefing_for_refusals_or_clarifications(fake_model, fake_writer):
    fake_model(FORECAST_FORM)
    ask(run_app(), "Will COPD deaths in the UK rise by 2030?")
    fake_model(CLARIFY_FORM)
    ask(run_app(), "What is the COPD burden in Wales?")
    assert fake_writer.prompts == []


# ================================================= the code's notes, under the briefing

ALL_AGES_COMPARE_FORM = model_form(
    "run_analysis", "compare", measure="Deaths", locations=["Japan", "Spain"], year=2023,
    metric="all-ages rate")
FAIR = "Age-standardised rates allow comparisons using a common reference"


def test_notes_come_directly_after_the_briefing_and_before_the_chart(fake_model, fake_writer):
    fake_model(TREND_FORM)
    fake_writer.reply = BRIEFING
    at = ask(run_app(), "How has the COPD death rate in Scotland changed since 2000?")
    order = element_types_in_ask_tab(at)
    briefing_at = next(i for i, (t, v) in enumerate(order) if t == "markdown" and v == BRIEFING)
    note_at = next(i for i, (t, v) in enumerate(order)
                   if t == "caption" and v.startswith("lower and upper are the 95%"))
    chart_at = next(i for i, (t, v) in enumerate(order) if t == "plotly_chart")
    assert briefing_at < note_at < chart_at
    # Each note is shown once, not repeated under the table.
    assert sum(v.startswith("lower and upper are the 95%") for t, v in order
               if t == "caption") == 1


def test_all_ages_comparison_shows_fair_comparison_note_whatever_the_briefing_says(
        fake_model, fake_writer):
    # A briefing that never mentions age-standardisation, as in test-set question T2.
    fake_model(ALL_AGES_COMPARE_FORM)
    at = ask(run_app(), "Compare all-age COPD death rates between Japan and Spain")
    assert FAIR in all_text(at.caption)


def test_notes_are_shown_even_when_the_briefing_is_withheld(fake_model, fake_writer):
    fake_model(ALL_AGES_COMPARE_FORM)
    fake_writer.reply = "Spain was 99.9 (interval 1.0 to 2.0)."
    at = ask(run_app(), "Compare all-age COPD death rates between Japan and Spain")
    assert "No written briefing this time" in all_text(at.caption)
    assert FAIR in all_text(at.caption)


def test_age_standardised_comparison_has_no_fair_comparison_note(fake_model):
    fake_model(COMPARE_FORM)
    at = ask(run_app(), "Compare COPD death rates across the UK nations")
    assert FAIR not in all_text(at.caption)


# ================================================= no measure named: code asks which

MOST_COPD_FORM = model_form(
    "run_analysis", "compare", measure="Prevalence",
    locations=["Japan", "Spain", "United Kingdom"],
    assumptions=["'most COPD' taken as the Prevalence measure"])
JAPAN_SPAIN_UK_DEATHS_FORM = model_form(
    "run_analysis", "compare", measure="Deaths", locations=["Japan", "Spain", "United Kingdom"])


def test_question_naming_no_measure_asks_which_even_if_claude_chose_one(fake_model, fake_writer):
    fake = fake_model(MOST_COPD_FORM, JAPAN_SPAIN_UK_DEATHS_FORM)
    at = ask(run_app(), "Which country has the most COPD?")
    assert "Which measure of COPD do you mean?" in all_text(at.info)
    assert [at.button(key=f"clarify_{i}").label for i in range(3)] == [
        "DALYs (healthy years of life lost)", "Deaths", "Prevalence (people living with COPD)"]
    assert len(charts(at)) == 1 and fake_writer.prompts == []   # Explore chart only: nothing run

    at.button(key="clarify_1").click().run()
    assert "Clarification: Deaths" in fake.prompts[1]
    assert "Claude chose an analysis: **Compare places**" in all_text(at.success)


# ================================================= the overlap fact among the code's notes

ENGLAND_WALES_FORM = model_form(
    "run_analysis", "compare", measure="Deaths", locations=["England", "Wales"], year=2023)
# Wales 25.2-31.9 and England 21.6-25.9 in 2023 (as displayed): 25.2 <= 25.9, so they overlap.
OVERLAP_NOTE = "The 95% uncertainty intervals for Wales and England overlap."


def test_overlap_fact_is_shown_among_the_notes_under_the_briefing(fake_model, fake_writer):
    fake_model(ENGLAND_WALES_FORM)
    fake_writer.reply = "Wales ranked first (95% uncertainty interval 25.2 to 31.9)."
    at = ask(run_app(), "Is England's COPD death rate significantly higher than Wales's?")
    order = element_types_in_ask_tab(at)
    briefing_at = next(i for i, (t, v) in enumerate(order)
                       if t == "markdown" and v.startswith("Wales ranked first"))
    note_at = next(i for i, (t, v) in enumerate(order) if t == "caption" and v == OVERLAP_NOTE)
    chart_at = next(i for i, (t, v) in enumerate(order) if t == "plotly_chart")
    assert briefing_at < note_at < chart_at


def test_overlap_fact_is_shown_even_if_the_briefing_is_withheld(fake_model, fake_writer):
    fake_model(ENGLAND_WALES_FORM)
    fake_writer.reply = "Wales was 99.9 (95% uncertainty interval 25.2 to 31.9)."
    at = ask(run_app(), "Is England's COPD death rate significantly higher than Wales's?")
    assert "No written briefing this time" in all_text(at.caption)
    assert OVERLAP_NOTE in all_text(at.caption)
