"""Check a briefing written by the model, before anyone sees it.

The writer (writer.py) only asks the model. This module only checks its text:
- every number in it must appear in the result table (or be one of the
  result's years, "100,000" or "95");
- at most 120 words;
- it must mention the uncertainty intervals;
- it must not use causal, forecasting or recommending language;
- if the numbers show a fall it must not say they rose (or were higher), and
  if they show a rise it must not say they fell (or were lower).
If any check fails, BriefingError is raised and the briefing must not be shown.
A failed briefing is withheld, never rewritten.

    check_briefing(briefing, result)   (returns nothing, or raises BriefingError)
"""

import re

from briefing.formatting import display_table

MAX_WORDS = 120
_ALWAYS_ALLOWED_NUMBERS = {"100000", "95"}
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_FORBIDDEN = re.compile(
    r"\b(cause[sd]?|causing|because|due to|driven by|attribut\w*|lead to|led to|"
    r"will|forecast\w*|predict\w*|project(?:ed|ion)s?|expect\w*|"
    r"should|recommend\w*|must|ought)\b",
    re.IGNORECASE,
)


# Words that describe the opposite direction to what the numbers show.
# "lower" is allowed when it means the bottom of an interval ("lower bound").
_RISE_WORDS = re.compile(
    r"\b(rose|rise[ns]?|rising|increas\w*|grew|grow\w*|higher)\b", re.IGNORECASE)
_FALL_WORDS = re.compile(
    r"\b(fell|fall(?:s|en|ing)?|decreas\w*|declin\w*|dropp?\w*|"
    r"lower(?!\s+(?:bound|limit|and upper|end)))\b", re.IGNORECASE)


class BriefingError(ValueError):
    """The model's briefing broke a rule, so it must not be shown."""


def _numbers_in(text):
    return {n.replace(",", "") for n in _NUMBER.findall(text)}


def check_briefing(briefing, result):
    """Raise BriefingError if the briefing breaks a rule that code can check."""
    if not briefing:
        raise BriefingError("The briefing was empty.")

    words = len(briefing.split())
    if words > MAX_WORDS:
        raise BriefingError(f"The briefing was {words} words; the limit is {MAX_WORDS}.")

    # Read the allowed numbers cell by cell (not from CSV text, where the commas
    # between cells would look like thousands separators).
    cells = display_table(result.table, result.metric).to_numpy().ravel()
    allowed = set(_ALWAYS_ALLOWED_NUMBERS) | _numbers_in(result.description)
    for cell in cells:
        allowed |= _numbers_in(str(cell))
    invented = sorted(_numbers_in(briefing) - allowed)
    if invented:
        raise BriefingError(
            "The briefing contained numbers that are not in the result table: "
            + ", ".join(invented))

    lowered = briefing.lower()
    if "interval" not in lowered and "uncertainty" not in lowered:
        raise BriefingError("The briefing did not mention the uncertainty intervals.")

    banned = sorted({m.group(0).lower() for m in _FORBIDDEN.finditer(briefing)})
    if banned:
        raise BriefingError(
            "The briefing used causal, forecasting or recommending language: "
            + ", ".join(f'"{b}"' for b in banned))

    direction = direction_of(result)
    wrong_words = {"fall": _RISE_WORDS, "rise": _FALL_WORDS}.get(direction)
    if wrong_words:
        found = sorted({m.group(0).lower() for m in wrong_words.finditer(briefing)})
        if found:
            raise BriefingError(
                f"The numbers show a {direction}, but the briefing says "
                + ", ".join(f'"{w}"' for w in found) + ".")


def direction_of(result):
    """'fall', 'rise' or None, read from the result table (not from the briefing).

    - percent change: the sign of the percent change;
    - trend: only if every year-on-year step goes the same way (a mixed trend
      has both falls and rises, so no single direction is enforced);
    - compare, or no change: None.
    """
    table = result.table
    if "item" in table:                                   # percent_change
        change = float(table.loc[table["item"] == "Percent change", "val"].iloc[0])
    elif "year" in table and "location" not in table and "rank" not in table:   # trend
        steps = table.sort_values("year")["val"].diff().dropna()
        if len(steps) == 0:
            return None
        if (steps < 0).all():
            return "fall"
        if (steps > 0).all():
            return "rise"
        return None
    else:                                                 # compare
        return None
    if change < 0:
        return "fall"
    if change > 0:
        return "rise"
    return None
