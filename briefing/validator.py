"""Check the form the model filled in, before anything is run.

The router (router.py) only asks the model. This module only checks its answer:
- the form hangs together (an analysis has its settings; a refusal has a reason;
  a clarification has a question and 2 to 4 options, each one complete choice a
  button can carry out, never "X or Y" or "say which");
- if the question names no measure (deaths, DALYs or prevalence), nothing is
  run: code asks which measure is meant, whatever Claude chose;
- every setting exists in the data and the years are in order;
- standard defaults are filled in by code and recorded as assumptions;
- the model's wording contains no numbers it was not given.

    check_form(form, question, dataset) -> Route   (or raises ValidationError)
"""

import re
from dataclasses import dataclass, field

from briefing.analyses import DEFAULT_METRIC, METRICS
from briefing.router import (
    ACTIONS, ANALYSES, ANALYSIS_FIELDS, PARAMETER_FIELDS, REFUSAL_REASONS,
)

# Numbers the model may mention besides years: "per 100,000" and "95% interval".
_ALWAYS_ALLOWED_NUMBERS = {"100000", "95"}
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")

# Words that name each measure in a question. If a question names none of the
# measures in the data, code asks which one is meant (Claude may not pick one).
# A measure not listed here is recognised by its own name only.
MEASURE_WORDS = {
    "Deaths": r"deaths?|die[sd]?|dying|mortality|fatal\w*|kill(?:s|ed)?",
    "DALYs": r"dalys?|disability[- ]adjusted|healthy (?:life|years?)|years of (?:healthy )?life",
    "Prevalence": r"prevalen\w*|li(?:ve|ves|ving) with|people (?:who )?(?:have|has|had|with)"
                  r"|cases|sufferers",
}
MEASURE_OPTIONS = {
    "Deaths": "Deaths",
    "DALYs": "DALYs (healthy years of life lost)",
    "Prevalence": "Prevalence (people living with COPD)",
}
MEASURE_QUESTION = "Which measure of COPD do you mean?"
MEASURE_EXPLANATION = ("The question does not say which measure it means, so the app "
                       "asks rather than choosing one.")

# A clarification option must be one complete choice that a button can carry out:
# not two choices ("X or Y") and nothing left for the user to fill in ("say which").
_INCOMPLETE_OPTION = re.compile(
    r"\b(or|say which|which one|you choose|you name|of your choice|choose|specify|any|"
    r"(?:one|a|another) (?:country|location|place|nation|year))\b|\.\.\.|…",
    re.IGNORECASE)


class ValidationError(ValueError):
    """The model's form could not be accepted. The app must not guess instead."""


@dataclass(frozen=True)
class Route:
    """A checked decision about what to do with a question."""
    action: str                                  # run_analysis, refuse or clarify
    analysis: str | None = None                  # for run_analysis
    parameters: dict = field(default_factory=dict)  # ready to pass to the analysis
    assumptions: tuple = ()                      # every interpretation, model's and code's
    refusal_reason: str | None = None            # for refuse
    explanation: str = ""                        # the model's own short explanation
    clarification_question: str | None = None    # for clarify
    clarification_options: tuple = ()            # for clarify: 2 to 4 options


# ---------------------------------------------------------------- check_form()

def check_form(form, question, dataset):
    """Check the model's form against the rules and the data; fill in defaults."""
    if not isinstance(form, dict):
        raise ValidationError("The model did not return a form.")

    action = form.get("action")
    if action not in ACTIONS:
        raise ValidationError(f"Unknown action {action!r}.")

    explanation = form.get("explanation")
    explanation = explanation.strip() if isinstance(explanation, str) else ""
    assumptions = form.get("assumptions") or []
    if not isinstance(assumptions, list) or not all(isinstance(a, str) for a in assumptions):
        raise ValidationError("The assumptions were not a list of sentences.")
    assumptions = [a.strip() for a in assumptions if a.strip()]

    if action == "refuse":
        reason = form.get("refusal_reason")
        if reason not in REFUSAL_REASONS:
            raise ValidationError(f"Refusal without a valid reason ({reason!r}).")
        _check_no_invented_numbers([explanation, *assumptions], question, dataset, [])
        return Route("refuse", refusal_reason=reason, explanation=explanation,
                     assumptions=tuple(assumptions))

    if action == "clarify":
        q = form.get("clarification_question")
        options = form.get("clarification_options")
        if not isinstance(q, str) or not q.strip():
            raise ValidationError("Clarification without a question.")
        if (not isinstance(options, list) or not 2 <= len(options) <= 4
                or not all(isinstance(o, str) and o.strip() for o in options)
                or len({o.strip() for o in options}) != len(options)):
            raise ValidationError("A clarification needs 2 to 4 different options.")
        options = [o.strip() for o in options]
        for option in options:
            found = _INCOMPLETE_OPTION.search(option)
            if found:
                raise ValidationError(
                    f'The option "{option}" is not one complete choice that a button can '
                    f'carry out (it says "{found.group(0)}").')
        _check_no_invented_numbers([explanation, q, *options, *assumptions],
                                   question, dataset, [])
        return Route("clarify", explanation=explanation, assumptions=tuple(assumptions),
                     clarification_question=q.strip(),
                     clarification_options=tuple(options))

    # action == "run_analysis"
    measure_question = ask_which_measure(question, dataset)
    if measure_question:
        return measure_question
    analysis = form.get("analysis")
    if analysis not in ANALYSES:
        raise ValidationError(f"Unknown or missing analysis {analysis!r}.")
    given = form.get("parameters")
    if not isinstance(given, dict):
        raise ValidationError("The settings were missing.")

    wanted = ANALYSIS_FIELDS[analysis]
    stray = [f for f in PARAMETER_FIELDS
             if f not in wanted and given.get(f) not in (None, [])]
    if stray:
        raise ValidationError(
            f"The {analysis} analysis does not take: {', '.join(stray)}.")

    parameters, defaults_used = _check_parameters(analysis, given, dataset)
    years = [v for k, v in parameters.items() if k.endswith("year")]
    _check_no_invented_numbers([explanation, *assumptions], question, dataset, years)

    return Route("run_analysis", analysis=analysis, parameters=parameters,
                 assumptions=tuple(assumptions + defaults_used), explanation=explanation)


# ---------------------------------------------------------------- checks

def names_a_measure(question, measure):
    """True if the question uses a word for this measure (see MEASURE_WORDS)."""
    words = MEASURE_WORDS.get(measure, re.escape(measure))
    return re.search(rf"\b(?:{words})\b", question, re.IGNORECASE) is not None


def ask_which_measure(question, dataset):
    """A clarification Route if the question names none of the data's measures, else None.

    Made by code, not by Claude, so the same question always gets the same answer.
    Each option names a measure, so choosing it answers the clarification.
    """
    measures = sorted(dataset["measure"].unique())
    if len(measures) < 2 or any(names_a_measure(question, m) for m in measures):
        return None
    return Route("clarify", explanation=MEASURE_EXPLANATION,
                 clarification_question=MEASURE_QUESTION,
                 clarification_options=tuple(MEASURE_OPTIONS.get(m, m) for m in measures))


def _check_parameters(analysis, given, dataset):
    """Check each setting against the data and fill in defaults (recorded as assumptions)."""
    measures = set(dataset["measure"])
    locations = set(dataset["location"])
    first, last = int(dataset["year"].min()), int(dataset["year"].max())
    defaults_used = []
    params = {}

    measure = given.get("measure")
    if measure not in measures:
        raise ValidationError(f"Missing or unknown measure {measure!r}.")
    params["measure"] = measure

    metric = given.get("metric")
    if metric is None:
        metric = DEFAULT_METRIC
        defaults_used.append(
            "Metric not stated: used the age-standardised rate per 100,000 (standard default).")
    elif metric not in METRICS:
        raise ValidationError(f"Unknown metric {metric!r}.")
    params["metric"] = metric

    def year_or_default(name, default, which):
        value = given.get(name)
        if value is None:
            label = name.replace("_", " ").capitalize()
            defaults_used.append(
                f"{label} not stated: used {default}, the {which} year in the data.")
            return default
        if isinstance(value, bool) or not isinstance(value, int) or not first <= value <= last:
            raise ValidationError(f"{name} {value!r} is not a year in the data ({first}-{last}).")
        return value

    if analysis == "compare":
        chosen = given.get("locations")
        if not isinstance(chosen, list) or len(chosen) < 2:
            raise ValidationError("Compare needs at least 2 locations.")
        if len(set(chosen)) != len(chosen):
            raise ValidationError("A location was listed more than once.")
        unknown = [loc for loc in chosen if loc not in locations]
        if unknown:
            raise ValidationError(f"Unknown location(s): {', '.join(map(str, unknown))}.")
        params["locations"] = list(chosen)
        params["year"] = year_or_default("year", last, "latest")
    else:
        location = given.get("location")
        if location not in locations:
            raise ValidationError(f"Missing or unknown location {location!r}.")
        params["location"] = location
        params["start_year"] = year_or_default("start_year", first, "first")
        params["end_year"] = year_or_default("end_year", last, "latest")
        if analysis == "trend" and params["start_year"] > params["end_year"]:
            raise ValidationError("The start year is after the end year.")
        if analysis == "percent_change" and params["start_year"] >= params["end_year"]:
            raise ValidationError("The start year must be before the end year.")

    ordered = {name: params[name] for name in ANALYSIS_FIELDS[analysis]}
    return ordered, defaults_used


def _numbers_in(text):
    return {n.replace(",", "") for n in _NUMBER.findall(text)}


def _check_no_invented_numbers(texts, question, dataset, years):
    """Reject the form if the model's text contains numbers it was not given.

    Allowed: numbers in the user's question, the years being analysed, the data's
    first and last year, and the fixed "100,000" and "95" (per 100,000; 95% interval).
    """
    allowed = (_numbers_in(question) | {str(y) for y in years}
               | {str(int(dataset["year"].min())), str(int(dataset["year"].max()))}
               | _ALWAYS_ALLOWED_NUMBERS)
    for text in texts:
        invented = _numbers_in(text) - allowed
        if invented:
            raise ValidationError(
                "The model's wording contained numbers that did not come from the "
                f"question or the data's years ({', '.join(sorted(invented))}).")
