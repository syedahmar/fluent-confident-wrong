"""Ask the model for a short plain-English briefing about ONE computed result.

The model is sent ONLY: the result's title, its unit, the result table (already
rounded for display, exactly as the app shows it), the direction of the change
and the highest and lowest values, and for a comparison whether each pair of
intervals overlaps (all worked out by code, so the model never compares
numbers), the assumptions, and the notes. It never sees the raw data or the
user's question.

This module only ASKS. checker.py CHECKS the briefing before anyone sees it.

    write_briefing(result, assumptions) -> str, unchecked   (or raises LLMError)
"""

from briefing.checker import MAX_WORDS, direction_of, extremes, moved_one_way, overlaps
from briefing.formatting import display_table
from briefing.llm import ask_text

# WORKSHOP GAP 3: the writer's rules (its system prompt).
# Write these from your SPEC.md (Part C, questions 9 to 11). The checker (checker.py) will test every
# briefing against strict rules, so your instructions should tell the model what
# the checker expects: numbers copied exactly from the table, at most MAX_WORDS
# words, the measure and unit, the uncertainty intervals, the notes, no causes,
# forecasts or recommendations, and the Direction, Highest, Lowest and Overlap
# lines used exactly as given.
INSTRUCTIONS = ""


def build_prompt(result, assumptions):
    """The only information the model receives: title, unit, table, assumptions, notes."""
    table_text = (display_table(result.table, result.metric)
                  .to_csv(index=False, lineterminator="\n").strip())
    assumption_lines = "\n".join(f"- {a}" for a in assumptions) or "- none"
    note_lines = "\n".join(f"- {n}" for n in result.notes) or "- none"
    return (
        "<result>\n"
        f"Title: {result.description}\n"
        f"Unit: {result.unit}\n"
        f"Result table:\n{table_text}\n"
        f"{direction_line(result)}"
        f"{extremes_lines(result)}"
        f"{overlap_lines(result)}"
        f"Assumptions:\n{assumption_lines}\n"
        f"Notes:\n{note_lines}\n"
        "</result>"
    )


def direction_line(result):
    """The 'Direction' line for the prompt, worked out by code ('' if none applies)."""
    direction = direction_of(result)
    if direction is None:
        return ""
    words = {"fall": "fell", "rise": "rose", "no change": "no change"}[direction]
    line = f"Direction (worked out by code): {words}"
    if not moved_one_way(result):
        line += (" from the first year to the last, but the values went both up"
                 " and down in between")
    return line + "\n"


def overlap_lines(result):
    """One 'Overlap' line per pair of places in a comparison, worked out by code."""
    facts = overlaps(result)
    if not facts:
        return ""
    return "".join(f"Overlap (worked out by code): the intervals for {a} and {b} "
                   f"{'overlap' if overlap else 'do not overlap'}\n"
                   for (a, b), overlap in facts.items())


def extremes_lines(result):
    """The 'Highest' and 'Lowest' lines for the prompt, worked out by code ('' if none)."""
    facts = extremes(result)
    if facts is None:
        return ""
    return "".join(f"{kind.capitalize()} value (worked out by code): {value} in "
                   f"{' and '.join(labels)}\n"
                   for kind, (value, labels) in facts.items())


def write_briefing(result, assumptions, ask=None):
    """Ask the model for a briefing about `result` and return its text, unchecked.

    Pass the result to checker.check_briefing() before showing it.
    `ask` is the function that talks to the model (default: llm.ask_text,
    looked up at call time so tests can replace it with a fake).
    """
    ask = ask or ask_text
    if not INSTRUCTIONS.strip():
        raise NotImplementedError("the writer's rules (INSTRUCTIONS in briefing/writer.py)")
    prompt = build_prompt(result, assumptions)
    return ask(prompt, system_prompt=INSTRUCTIONS).strip()
