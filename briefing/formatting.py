"""Round analysis results for display. No calculation happens here.

The app shows this table, and the briefing writer is given exactly the same
text, so every number in a briefing can be checked against what is on screen.
"""

import pandas as pd


def fmt_number(value, metric, sign=False):
    """Counts to whole numbers, rates to one decimal place; '—' if not available."""
    if pd.isna(value):
        return "—"
    decimals = 0 if metric == "number" else 1
    return f"{value:{'+' if sign else ''},.{decimals}f}"


def display_table(table, metric):
    """A rounded, readable copy of an analysis result table (all text)."""
    shown = pd.DataFrame()
    if "rank" in table:
        shown["Rank"] = table["rank"].astype(str)
    if "item" in table:
        shown["Item"] = table["item"]
    if "location" in table:
        shown["Location"] = table["location"]
    if "year" in table:
        shown["Year"] = ["" if pd.isna(y) else str(int(y)) for y in table["year"]]
    values = []
    for item, value in zip(table.get("item", [None] * len(table)), table["val"]):
        if item == "Percent change":
            values.append(f"{value:+.1f}%")
        else:
            values.append(fmt_number(value, metric, sign=(item == "Absolute change")))
    shown["Value"] = values
    shown["Lower (95% UI)"] = [fmt_number(v, metric) for v in table["lower"]]
    shown["Upper (95% UI)"] = [fmt_number(v, metric) for v in table["upper"]]
    return shown.reset_index(drop=True)
