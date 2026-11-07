"""Tests for briefing/validator.py: checking the form the model filled in.

These give the validator hand-written forms, so no model is involved at all.
(Moved unchanged from tests/test_router.py when the checks moved to validator.py.)
"""

import pandas as pd
import pytest

from briefing.validator import Route, ValidationError, check_form

# A tiny made-up dataset: places A, B, C; years 2000-2005; two measures.
SMALL = pd.DataFrame(
    [dict(measure=m, location=loc, sex="Both", age="Age-standardized", cause="COPD",
          metric="Rate", year=y, val=1.0, upper=2.0, lower=0.5)
     for m in ["Deaths", "Prevalence"] for loc in ["A", "B", "C"] for y in range(2000, 2006)]
)

EMPTY_PARAMETERS = dict(measure=None, metric=None, location=None, locations=None,
                        start_year=None, end_year=None, year=None)


def form(action="run_analysis", analysis=None, assumptions=(), refusal_reason=None,
         explanation="Chosen because it fits.", clarification_question=None,
         clarification_options=None, **parameters):
    """Build a form like the model returns; unspecified boxes are empty (null)."""
    return {
        "action": action, "analysis": analysis,
        "parameters": {**EMPTY_PARAMETERS, **parameters},
        "assumptions": list(assumptions) if isinstance(assumptions, tuple) else assumptions,
        "refusal_reason": refusal_reason,
        "explanation": explanation, "clarification_question": clarification_question,
        "clarification_options": clarification_options,
    }


def check(f, question="A question about deaths in A"):
    return check_form(f, question, SMALL)


# ================================================= run_analysis: accepted forms

def test_trend_with_years_given():
    r = check(form(analysis="trend", measure="Deaths", location="A", metric="number",
                   start_year=2001, end_year=2004, assumptions=["'changed' taken as trend"]),
              "How have deaths in A changed 2001 to 2004?")
    assert r == Route("run_analysis", analysis="trend",
                      parameters=dict(measure="Deaths", location="A", metric="number",
                                      start_year=2001, end_year=2004),
                      assumptions=("'changed' taken as trend",),
                      explanation="Chosen because it fits.")


def test_trend_defaults_are_filled_and_recorded():
    r = check(form(analysis="trend", measure="Deaths", location="A"))
    assert r.parameters == dict(measure="Deaths", location="A",
                                metric="age-standardised rate",
                                start_year=2000, end_year=2005)
    assert r.assumptions == (
        "Metric not stated: used the age-standardised rate per 100,000 (standard default).",
        "Start year not stated: used 2000, the first year in the data.",
        "End year not stated: used 2005, the latest year in the data.",
    )


def test_compare_defaults_to_latest_year():
    r = check(form(analysis="compare", measure="Prevalence", locations=["B", "A"]))
    assert r.parameters == dict(measure="Prevalence", locations=["B", "A"], year=2005,
                                metric="age-standardised rate")
    assert "Year not stated: used 2005, the latest year in the data." in r.assumptions


def test_percent_change_since_a_year():
    r = check(form(analysis="percent_change", measure="Deaths", location="C",
                   start_year=2002), "By how much have deaths in C changed since 2002?")
    assert r.parameters == dict(measure="Deaths", location="C", start_year=2002,
                                end_year=2005, metric="age-standardised rate")


def test_long_explanation_is_accepted():
    long = "This is a long explanation. " * 10
    r = check(form(analysis="trend", measure="Deaths", location="A", explanation=long))
    assert r.explanation == long.strip()


# ================================================= run_analysis: rejected forms

@pytest.mark.parametrize("bad, message", [
    (form(analysis="forecast", measure="Deaths", location="A"), "Unknown or missing analysis"),
    (form(analysis=None, measure="Deaths", location="A"), "Unknown or missing analysis"),
    (form(analysis="trend", location="A"), "unknown measure"),
    (form(analysis="trend", measure="Asthma", location="A"), "unknown measure 'Asthma'"),
    (form(analysis="trend", measure="Deaths"), "unknown location"),
    (form(analysis="trend", measure="Deaths", location="India"), "unknown location 'India'"),
    (form(analysis="trend", measure="Deaths", location="A", metric="crude"), "Unknown metric"),
    (form(analysis="trend", measure="Deaths", location="A", start_year=1999), "not a year in the data"),
    (form(analysis="trend", measure="Deaths", location="A", end_year=2030), "not a year in the data"),
    (form(analysis="trend", measure="Deaths", location="A", start_year=2004, end_year=2001), "after the end year"),
    (form(analysis="trend", measure="Deaths", location="A", year=2003), "does not take: year"),
    (form(analysis="trend", measure="Deaths", location="A", locations=["A", "B"]), "does not take: locations"),
    (form(analysis="compare", measure="Deaths", locations=["A"]), "at least 2 locations"),
    (form(analysis="compare", measure="Deaths", locations=["A", "A"]), "more than once"),
    (form(analysis="compare", measure="Deaths", locations=["A", "Z"]), "Unknown location"),
    (form(analysis="compare", measure="Deaths", locations=["A", "B"], location="A"), "does not take: location"),
    (form(analysis="compare", measure="Deaths", locations=["A", "B"], start_year=2001), "does not take: start_year"),
    (form(analysis="percent_change", measure="Deaths", location="A", start_year=2003, end_year=2003), "must be before"),
    (form(analysis="percent_change", measure="Deaths", location="A", start_year=2005), "must be before"),
    ({"action": "answer"}, "Unknown action"),
    ("not a form", "did not return a form"),
    ({**form(analysis="trend", measure="Deaths", location="A"), "parameters": None}, "settings were missing"),
    (form(analysis="trend", measure="Deaths", location="A", assumptions="not a list"), "assumptions"),
])
def test_bad_forms_are_rejected(bad, message):
    with pytest.raises(ValidationError, match=message):
        check(bad)


# ================================================= numbers in the model's wording

@pytest.mark.parametrize("text", [
    "Deaths fell by 22% in A.",
    "A has about 1,500 deaths a year.",
    "The rate is 33.9 per 100,000.",
])
def test_invented_numbers_are_rejected(text):
    with pytest.raises(ValidationError, match="numbers"):
        check(form(analysis="trend", measure="Deaths", location="A", explanation=text))
    with pytest.raises(ValidationError, match="numbers"):
        check(form(analysis="trend", measure="Deaths", location="A", assumptions=[text]))


def test_invented_numbers_rejected_in_refusals_and_clarifications_too():
    with pytest.raises(ValidationError, match="numbers"):
        check(form("refuse", refusal_reason="causal", explanation="Deaths rose 12% for reasons."))
    with pytest.raises(ValidationError, match="numbers"):
        check(form("clarify", clarification_question="Which of 7 measures?",
                   clarification_options=["Deaths", "Prevalence"]))


def test_allowed_numbers_are_accepted():
    # Years in the question, the data's first/last year, 100,000 and 95 are fine.
    r = check(form(analysis="trend", measure="Deaths", location="A", start_year=2002,
                   explanation="A trend from 2002 to 2005 as a rate per 100,000 with 95% intervals.",
                   assumptions=["'since 2002' taken as start year 2002", "Data begin in 2000."]),
              "How have deaths in A changed since 2002?")
    assert r.analysis == "trend"


# ================================================= refuse

@pytest.mark.parametrize("reason", ["forecast", "causal", "outside_data", "not_an_analysis"])
def test_refusals_are_accepted(reason):
    r = check(form("refuse", refusal_reason=reason, explanation="This cannot be answered."))
    assert r == Route("refuse", refusal_reason=reason, explanation="This cannot be answered.")


@pytest.mark.parametrize("reason", [None, "too_hard"])
def test_refusal_needs_a_valid_reason(reason):
    with pytest.raises(ValidationError, match="valid reason"):
        check(form("refuse", refusal_reason=reason))


def test_refusal_ignores_any_settings_filled_in():
    r = check(form("refuse", refusal_reason="forecast", measure="Deaths", location="A"))
    assert r.parameters == {} and r.analysis is None


# ================================================= clarify

def test_clarify_is_accepted():
    r = check(form("clarify", clarification_question="Which measure do you mean?",
                   clarification_options=["Deaths", "DALYs", "Prevalence"]))
    assert r.action == "clarify"
    assert r.clarification_question == "Which measure do you mean?"
    assert r.clarification_options == ("Deaths", "DALYs", "Prevalence")


@pytest.mark.parametrize("question, options", [
    (None, ["Deaths", "DALYs"]),
    ("  ", ["Deaths", "DALYs"]),
    ("Which?", None),
    ("Which?", ["Deaths"]),
    ("Which?", ["a", "b", "c", "d", "e"]),
    ("Which?", ["Deaths", "Deaths"]),
    ("Which?", ["Deaths", ""]),
])
def test_bad_clarifications_are_rejected(question, options):
    with pytest.raises(ValidationError):
        check(form("clarify", clarification_question=question, clarification_options=options))


# ================================================= a question that names no measure

from briefing.validator import MEASURE_QUESTION, names_a_measure


@pytest.mark.parametrize("question", [
    "Which country has the most COPD?",            # test-set T1
    "What is the COPD burden in A?",
    "How bad is COPD in A?",
    "Where has COPD improved most?",
    "Compare A and B",
])
def test_no_measure_named_means_code_asks_which_whatever_claude_chose(question):
    # Claude chose an analysis and a measure anyway: code asks instead of running it.
    r = check(form(analysis="compare", measure="Prevalence", locations=["A", "B"],
                   assumptions=["'most COPD' taken as Prevalence"]), question)
    assert r == Route("clarify", explanation=r.explanation,
                      clarification_question=MEASURE_QUESTION,
                      clarification_options=("Deaths", "Prevalence (people living with COPD)"))
    assert r.parameters == {} and r.assumptions == ()       # nothing chosen, nothing run


def test_measure_options_come_from_the_data_and_each_names_its_measure():
    from briefing.validator import ask_which_measure
    r = ask_which_measure("Which country has the most COPD?", SMALL)
    for option, measure in zip(r.clarification_options, ["Deaths", "Prevalence"]):
        assert names_a_measure(option, measure)       # clicking it answers the question
        assert ask_which_measure(f"Which country has the most COPD?\nClarification: {option}",
                                 SMALL) is None


def test_one_measure_in_the_data_needs_no_question():
    one = SMALL[SMALL["measure"] == "Deaths"]
    r = check_form(form(analysis="trend", measure="Deaths", location="A"),
                   "How has COPD changed in A?", one)
    assert r.action == "run_analysis"


@pytest.mark.parametrize("question, measure", [
    ("COPD deaths in France", "Deaths"), ("the COPD death rate", "Deaths"),
    ("COPD mortality in Japan", "Deaths"), ("How many people died of COPD", "Deaths"),
    ("COPD DALYs in Scotland", "DALYs"), ("Rank by COPD DALY rate", "DALYs"),
    ("disability-adjusted life years", "DALYs"), ("healthy years lost to COPD", "DALYs"),
    ("COPD prevalence in Ireland", "Prevalence"), ("people living with COPD", "Prevalence"),
    ("How many people have COPD", "Prevalence"),
])
def test_words_that_name_a_measure(question, measure):
    assert names_a_measure(question, measure)


@pytest.mark.parametrize("question", [
    "Which country has the most COPD?", "What is the COPD burden?", "How bad is COPD?",
    "Where has COPD improved most?", "Daily COPD figures",       # "Daily" is not "DALY"
])
def test_words_that_do_not_name_a_measure(question):
    assert not any(names_a_measure(question, m) for m in ["Deaths", "DALYs", "Prevalence"])


def test_refusal_is_not_turned_into_a_question():
    r = check(form("refuse", refusal_reason="outside_data"), "What is COPD like in India?")
    assert r.action == "refuse"


# ================================================= every option is one complete choice

@pytest.mark.parametrize("option", [
    "Percent change since 2000 for Wales or Northern Ireland (say which)",   # test-set M6
    "Percent change in COPD deaths for one country you name",               # test-set T8
    "Percent change in COPD deaths for one location you choose",
    "Deaths or prevalence",
    "A country of your choice",
    "Compare any two places",
    "Please specify the years",
    "Percent change for England, Scotland, …",
])
def test_option_that_a_button_cannot_carry_out_is_rejected(option):
    with pytest.raises(ValidationError, match="not one complete choice"):
        check(form("clarify", clarification_question="Which would you like?",
                   clarification_options=["Percent change in deaths since 2000 for England",
                                          option]))


def test_complete_specific_options_are_accepted():
    options = ["Percent change in COPD deaths since 2000 for England",
               "Percent change in COPD deaths since 2000 for Northern Ireland",
               "Compare COPD death rates across England, Scotland, Wales and Northern Ireland"
               " in the latest year",
               "Healthy years of life lost to COPD (DALYs)"]
    r = check(form("clarify", clarification_question="Which would you like?",
                   clarification_options=options))
    assert r.clarification_options == tuple(options)
