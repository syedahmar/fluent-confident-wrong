"""Ask the model to choose ONE approved analysis for a user's question.

The language model only fills in a form (a JSON schema): which action to take,
which analysis, and which settings. It never answers the question and never
produces numbers. This module only ASKS; validator.py CHECKS the form, fills
in standard defaults and returns a Route. The app runs the analysis from that.

    route(question, dataset) -> the model's filled-in form (a dictionary)
                                (or raises RouteError / LLMError)
"""

from briefing.analyses import METRIC_LABELS, METRICS
from briefing.llm import ask_structured

ACTIONS = ["run_analysis", "refuse", "clarify"]
ANALYSES = ["trend", "compare", "percent_change"]
REFUSAL_REASONS = ["forecast", "causal", "outside_data", "not_an_analysis"]

# Which settings each analysis takes (in the order its function takes them).
ANALYSIS_FIELDS = {
    "trend": ["measure", "location", "metric", "start_year", "end_year"],
    "compare": ["measure", "locations", "year", "metric"],
    "percent_change": ["measure", "location", "start_year", "end_year", "metric"],
}
PARAMETER_FIELDS = ["measure", "metric", "location", "locations",
                    "start_year", "end_year", "year"]

MAX_QUESTION_LENGTH = 1000

MEASURE_DESCRIPTIONS = {
    "Deaths": "deaths from COPD",
    "DALYs": "disability-adjusted life years: years of healthy life lost to COPD, "
             "through early death and through living with the disease",
    "Prevalence": "people living with COPD",
}
METRIC_DESCRIPTIONS = {
    "age-standardised rate": "rate per 100,000, adjusted for age structure so places "
                             "and years can be compared fairly (the DEFAULT)",
    "all-ages rate": "crude rate per 100,000, not adjusted for age",
    "number": "count of deaths, DALYs or people",
}


class RouteError(ValueError):
    """The question cannot be sent to the model (empty or too long)."""


# ---------------------------------------------------------------- the form

def _nullable_enum(values):
    return {"enum": list(values) + [None]}


def build_schema(dataset):
    """WORKSHOP GAP 1: the boxes that read the question (a JSON schema).

    Write this from your SPEC.md (Part A, question 1). The form needs boxes for
    the details that can be picked out of a question: analysis (one of
    ANALYSES) and parameters (measure, metric, location, locations,
    start_year, end_year, year). Build the dropdowns (enums) from the data
    itself: dataset["measure"], dataset["location"] and the years in
    dataset["year"], so the model can only choose what is really there.

    Gap 2 adds the decision boxes to this same form (action, refusal_reason,
    assumptions, explanation, clarification_question and
    clarification_options): see SPEC.md Part B, question 2. The finished form
    has all of them.
    """
    raise NotImplementedError("the router's form (build_schema in briefing/router.py)")


# ---------------------------------------------------------------- the instructions

def build_instructions(dataset):
    """WORKSHOP GAP 2: the model's instructions for filling in the form.

    Write this from your SPEC.md (Part B, questions 3 to 8). Say what is in the data (and nothing
    else), what each approved analysis is for, the defaults the app applies,
    when to run an analysis, when to ask a clarifying question and when to
    refuse (and why), how to interpret place names (see _place_guidance below),
    and that the model never states or calculates numbers. List the real
    measures, locations and years from `dataset`. Also add the decision boxes
    to the form in build_schema (SPEC.md Part B, question 2).
    """
    raise NotImplementedError("the router's instructions (build_instructions in briefing/router.py)")


UK = "United Kingdom"
UK_NATIONS = ["England", "Scotland", "Wales", "Northern Ireland"]
USA = "United States of America"


def _place_guidance(locations):
    """Extra notes about places, only for places that are actually in the data."""
    notes, rules = "", ""
    nations = [n for n in UK_NATIONS if n in locations]
    if UK in locations:
        rules += ('\n- "UK", "the United Kingdom", "Britain", "Great Britain" -> United '
                  "Kingdom (for Britain or Great Britain, note in assumptions that the "
                  "data's UK also includes Northern Ireland).")
        if nations:
            notes = (f'\n"United Kingdom" is the whole UK. {", ".join(nations)} '
                     "are also listed separately; they are parts of the United Kingdom.")
    if len(nations) >= 2:
        rules += (f'\n- "the UK nations" or "the four nations" -> {", ".join(nations)}.')
        if UK in locations:
            rules += (f'\n- "all countries" -> every location except {", ".join(nations)}, '
                      "so the UK is not counted twice; note this in assumptions.")
    if USA in locations:
        rules += '\n- "US", "USA", "America" -> United States of America.'
    return notes, rules


# ---------------------------------------------------------------- route()

def route(question, dataset, ask=None):
    """Ask the model to fill in the form for `question` and return it, unchecked.

    Pass the result to validator.check_form() before using it.
    `ask` is the function that talks to the model (default: llm.ask_structured,
    looked up at call time so tests can replace it with a fake).
    Raises RouteError if the question is empty or too long, and LLMError if
    Claude cannot be reached.
    """
    ask = ask or ask_structured
    if not isinstance(question, str) or not question.strip():
        raise RouteError("Please type a question.")
    question = question.strip()
    if len(question) > MAX_QUESTION_LENGTH:
        raise RouteError(
            f"Please shorten the question to under {MAX_QUESTION_LENGTH} characters.")

    safe_question = question.replace("<question>", "").replace("</question>", "")
    form = ask(
        f"<question>\n{safe_question}\n</question>",
        build_schema(dataset),
        system_prompt=build_instructions(dataset),
    )
    return form
