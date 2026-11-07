"""The whole path a question takes, shared by the app and scripts/run_test_set.py.

    outcome = choose_and_run(question, data)   # router asks, validator checks, code runs
    add_briefing(outcome)                      # writer asks, checker checks

The outcome is a dict with "question" and exactly one of:
- "notice":   the question was empty;
- "error":    Claude could not be reached (message);
- "rejected": Claude's form failed the checks, or the analysis refused the
              settings; nothing was run (message);
- "route":    a checked Route. If its action is "run_analysis", "result" holds
              the computed Result.
add_briefing() then adds either "briefing" (passed every check) or
"briefing_problem" (why there is none). When the checker withheld a briefing,
"withheld_briefing" keeps its text and "flagged_numbers" lists the numbers that
were not in the result table. The app never shows a withheld briefing.

The two steps are separate so the app can show a different "please wait" message
for each.
"""

from briefing.analyses import AnalysisError, compare, percent_change, trend
from briefing.checker import BriefingError, check_briefing, numbers_not_in_table, overlaps
from briefing.llm import LLMError
from briefing.router import RouteError, route
from briefing.validator import ValidationError, check_form
from briefing.writer import write_briefing

APPROVED_ANALYSES = {"trend": trend, "compare": compare, "percent_change": percent_change}

REFUSAL_MESSAGES = {
    "forecast": "This asks for a forecast or prediction. The data only covers "
                "{first}–{last}, and this app does not make predictions.",
    "causal": "This asks why something happened or what caused it. The data shows "
              "how much COPD there is, not the reasons behind it.",
    "outside_data": "This needs something that isn't in the data, such as another "
                    "place, disease, sex or age group.",
    "not_an_analysis": "This isn't a request for COPD figures that the app can provide.",
}


def code_notes(result):
    """The notes code attaches to a result, shown under the briefing whatever the
    briefing says: the analysis's own notes, plus (for a comparison) which
    places' intervals overlap, as worked out by code (checker.overlaps)."""
    note = overlap_note(result)
    return tuple(result.notes) + ((note,) if note else ())


def overlap_note(result):
    """One sentence saying which places' 95% intervals overlap ('' if not a comparison)."""
    facts = overlaps(result)
    if not facts:
        return ""
    if len(facts) == 1:
        (a, b), overlap = next(iter(facts.items()))
        verb = "overlap" if overlap else "do not overlap"
        return f"The 95% uncertainty intervals for {a} and {b} {verb}."
    if all(facts.values()):
        return "All of these places' 95% uncertainty intervals overlap one another."
    if not any(facts.values()):
        return "None of these places' 95% uncertainty intervals overlap."
    pairs = "; ".join(f"{a} and {b}" for (a, b), overlap in facts.items() if overlap)
    return f"These pairs of 95% uncertainty intervals overlap: {pairs}. No other pairs overlap."


def choose_and_run(question, data):
    """Ask Claude to choose an analysis, check its choice, and run it if approved."""
    if not question.strip():
        return {"question": question, "notice": "Please type a question first."}
    try:
        form = route(question, data)                       # the router only asks
        checked = check_form(form, question.strip(), data)  # the validator only checks
    except LLMError as e:
        return {"question": question, "error": str(e)}
    except NotImplementedError as e:   # a workshop gap not yet built (starter branch)
        return {"question": question, "notice": f"Not built yet: {e}"}
    except (RouteError, ValidationError) as e:
        return {"question": question, "rejected": str(e)}

    outcome = {"question": question, "route": checked}
    if checked.action == "run_analysis":
        # Tested Python code does the calculation; the model's form only chose it.
        try:
            outcome["result"] = APPROVED_ANALYSES[checked.analysis](
                **checked.parameters, data=data)
        except AnalysisError as e:
            return {"question": question, "rejected": str(e)}
    return outcome


def add_briefing(outcome):
    """If an analysis ran, ask Claude for a briefing and check it. Returns the outcome."""
    if "result" not in outcome:
        return outcome
    result = outcome["result"]
    try:
        text = write_briefing(result, outcome["route"].assumptions)  # only asks
    except LLMError as e:
        outcome["briefing_problem"] = str(e)
        return outcome
    except NotImplementedError as e:   # a workshop gap not yet built (starter branch)
        outcome["briefing_problem"] = f"not built yet: {e}"
        return outcome
    try:
        check_briefing(text, result)                                 # only checks
        outcome["briefing"] = text
    except BriefingError as e:
        outcome["briefing_problem"] = str(e)
        outcome["withheld_briefing"] = text
        outcome["flagged_numbers"] = numbers_not_in_table(text, result)
    return outcome
