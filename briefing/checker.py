"""Check a briefing written by the model, before anyone sees it.

The writer (writer.py) only asks the model. This module only checks its text:
- every number in it must appear in the result table (or be one of the
  result's years, "100,000" or "95");
- at most 120 words;
- it must mention the uncertainty intervals;
- it must not use causal, forecasting or recommending language;
- for a percent change or a trend it must state the direction in words that
  match the numbers: a fall word ("fell", "decreased", ...) for a fall, a rise
  word ("rose", "increased", ...) for a rise, or "no change" when the change
  is exactly zero. It must not use words for the opposite direction (except in
  a trend that went both up and down along the way).
If any check fails, BriefingError is raised and the briefing must not be shown.
A failed briefing is withheld, never rewritten.

    check_briefing(briefing, result)   (returns nothing, or raises BriefingError)
"""

import re

from briefing.formatting import display_table

MAX_WORDS = 120
_ALWAYS_ALLOWED_NUMBERS = {"100000", "95"}
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
# Causal claims are banned as phrases ("because of", "due to"...), not single
# words: "because" on its own is often used to explain the method ("Because the
# rate is age-standardised, it adjusts for..."), which is fine.
_FORBIDDEN = re.compile(
    r"\b(because of|due to|caused by|causes? of|led to|leads? to|leading to|"
    r"driven by|as a result of|attribut\w* to|owing to|"
    r"will|forecast\w*|predict\w*|project(?:ed|ion)s?|expect\w*|"
    r"should|recommend\w*|must|ought)\b",
    re.IGNORECASE,
)


# Words for each direction. A briefing must use one for the direction the
# numbers show, and (unless a trend went both ways) none for the opposite.
# "lower" is allowed when it means the bottom of an interval ("lower bound").
_RISE_WORDS = re.compile(
    r"\b(rose|rise[ns]?|rising|increas\w*|grew|grow\w*|higher)\b", re.IGNORECASE)
_FALL_WORDS = re.compile(
    r"\b(fell|fall(?:s|en|ing)?|decreas\w*|declin\w*|dropp?\w*|"
    r"lower(?!\s+(?:bound|limit|and upper|end)))\b", re.IGNORECASE)
_NO_CHANGE = re.compile(r"\bno change\b", re.IGNORECASE)


class BriefingError(ValueError):
    """The model's briefing broke a rule, so it must not be shown."""


def _numbers_in(text):
    return {n.replace(",", "") for n in _NUMBER.findall(text)}


def numbers_not_in_table(briefing, result):
    """The numbers in the briefing that are not in the result table, sorted
    (commas removed). Years in the result's title, "100000" and "95" are allowed."""
    # Read the allowed numbers cell by cell (not from CSV text, where the commas
    # between cells would look like thousands separators).
    cells = display_table(result.table, result.metric).to_numpy().ravel()
    allowed = set(_ALWAYS_ALLOWED_NUMBERS) | _numbers_in(result.description)
    for cell in cells:
        allowed |= _numbers_in(str(cell))
    return sorted(_numbers_in(briefing or "") - allowed)


def check_briefing(briefing, result):
    """Raise BriefingError if the briefing breaks a rule that code can check."""
    if not briefing:
        raise BriefingError("The briefing was empty.")

    words = len(briefing.split())
    if words > MAX_WORDS:
        raise BriefingError(f"The briefing was {words} words; the limit is {MAX_WORDS}.")

    invented = numbers_not_in_table(briefing, result)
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

    _check_direction(briefing, result)


def _check_direction(briefing, result):
    """The briefing must state the direction the numbers show, and not the opposite."""
    direction = direction_of(result)
    if direction is None:                       # compare, or a single year
        return
    # 1. No words for the opposite direction (a mixed trend went both ways, so
    #    both kinds of word are allowed there).
    if moved_one_way(result):
        wrong = {"fall": [_RISE_WORDS], "rise": [_FALL_WORDS],
                 "no change": [_RISE_WORDS, _FALL_WORDS]}[direction]
        found = sorted({m.group(0).lower() for p in wrong for m in p.finditer(briefing)})
        if found:
            raise BriefingError(
                f"The numbers show {_A[direction]}, but the briefing says "
                + ", ".join(f'"{w}"' for w in found) + ".")
    # 2. At least one word for the direction the numbers show.
    required = {"fall": _FALL_WORDS, "rise": _RISE_WORDS, "no change": _NO_CHANGE}[direction]
    if not required.search(briefing):
        word = {"fall": '"fell"', "rise": '"rose"', "no change": '"no change"'}[direction]
        raise BriefingError(
            f"The numbers show {_A[direction]}, but the briefing does not say so "
            f"in words (for example {word}).")


_A = {"fall": "a fall", "rise": "a rise", "no change": "no change"}


def direction_of(result):
    """'fall', 'rise', 'no change' or None, read from the result table (never
    from the briefing). The full-precision values are used, so "no change"
    means exactly zero.

    - percent change: the sign of the percent change;
    - trend: the last year's value minus the first year's;
    - compare, a single year, or a percent change that could not be calculated: None.
    """
    table = result.table
    if "item" in table:                                   # percent_change
        change = float(table.loc[table["item"] == "Percent change", "val"].iloc[0])
    elif _is_trend(table):
        values = table.sort_values("year")["val"]
        if len(values) < 2:
            return None
        change = float(values.iloc[-1]) - float(values.iloc[0])
    else:                                                 # compare
        return None
    if change != change:                                  # NaN: not calculable
        return None
    if change < 0:
        return "fall"
    if change > 0:
        return "rise"
    return "no change"


def _is_trend(table):
    return "year" in table and "location" not in table and "rank" not in table


def moved_one_way(result):
    """True unless the result is a trend that went both up and down along the way."""
    table = result.table
    if not _is_trend(table) or "item" in table:
        return True
    steps = table.sort_values("year")["val"].diff().dropna()
    return bool((steps <= 0).all() or (steps >= 0).all())
