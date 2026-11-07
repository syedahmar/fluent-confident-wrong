"""COPD burden briefing app.

Run it from the project folder with:   streamlit run app.py

Every number shown here comes from the tested functions in briefing/.
This file only arranges the page.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from briefing.analyses import (
    MEASURE_LABELS, METRIC_LABELS, METRICS, AnalysisError, compare, percent_change, trend,
)
from briefing.data import DataFileError, load, load_info
from briefing.formatting import display_table, fmt_number as _fmt_number
from briefing.llm import LLMError
from briefing.router import RouteError, route
from briefing.validator import ValidationError, check_form
from briefing.checker import BriefingError, check_briefing
from briefing.writer import write_briefing

MAX_LOCATIONS = 8

# Line colours, in a fixed order checked for colour-blind readers.
# Each location keeps its colour while it stays selected.
COLOURS_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100",
                 "#e87ba4", "#008300", "#6250d6", "#e34948"]
COLOURS_DARK = ["#3987e5", "#d95926", "#199e70", "#c98500",
                "#d55181", "#008300", "#9085e9", "#e66767"]

MEASURE_ORDER = ["Deaths", "DALYs", "Prevalence"]

AGE_STANDARDISED_CAPTION = (
    "**Age-standardised** rates adjust for differences in age structure, so places "
    "and years can be compared as if they all had the same population age mix "
    "(the GBD standard population)."
)


@st.cache_data
def get_data():
    return load()


# ---------------------------------------------------------------- helpers

def palette():
    try:
        dark = st.context.theme.type == "dark"
    except Exception:
        dark = False
    return COLOURS_DARK if dark else COLOURS_LIGHT


def colour_slots(selected):
    """Give each selected location a colour slot that it keeps while selected."""
    slots = st.session_state.setdefault("colour_slots", {})
    for loc in list(slots):
        if loc not in selected:
            del slots[loc]
    for loc in selected:
        if loc not in slots:
            used = set(slots.values())
            slots[loc] = min(i for i in range(MAX_LOCATIONS) if i not in used)
    return slots


def transparent(hex_colour, alpha):
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha})"


# ---------------------------------------------------------------- tabs

def explore_tab(data):
    measures = [m for m in MEASURE_ORDER if m in set(data["measure"])]
    measures += sorted(set(data["measure"]) - set(measures))
    first, last = int(data["year"].min()), int(data["year"].max())

    col1, col2 = st.columns(2)
    measure = col1.selectbox("Measure", measures)
    metric = col2.selectbox("Metric", list(METRICS),
                            format_func=lambda m: METRIC_LABELS[m].capitalize())
    locations = st.multiselect(
        f"Locations (up to {MAX_LOCATIONS})", sorted(data["location"].unique()),
        default=["United Kingdom"], max_selections=MAX_LOCATIONS,
    )
    start, end = st.slider("Years", first, last, (first, last))
    show_intervals = st.checkbox("Show 95% uncertainty intervals", value=True)

    if not locations:
        st.info("Choose at least one location.")
        return

    try:
        results = {loc: trend(measure, loc, metric, start, end, data=data)
                   for loc in locations}
    except AnalysisError as e:
        st.error(str(e))
        return

    colours = palette()
    slots = colour_slots(locations)
    series = [(loc, results[loc].table, colours[slots[loc]]) for loc in locations]
    st.plotly_chart(trend_figure(series, measure, metric, start, end, show_intervals),
                    width="stretch")
    if metric == "age-standardised rate":
        st.caption(AGE_STANDARDISED_CAPTION)

    for note in results[locations[0]].notes:
        st.caption(note)

    with st.expander("Show the numbers as a table"):
        table = pd.concat(
            [results[loc].table.assign(location=loc) for loc in locations]
        )[["location", "year", "val", "lower", "upper"]]
        st.dataframe(display_table(table, metric), hide_index=True,
                     width="stretch")


# ---------------------------------------------------------------- charts and tables
# These only draw and round. Every value comes from an analysis result table.

def _value_format(metric):
    return ",.0f" if metric == "number" else ",.1f"


def _title(measure, metric, when, where=None):
    place = f" in {where}" if where else ""
    return f"COPD {MEASURE_LABELS.get(measure, measure)}{place}, {METRIC_LABELS[metric]}, {when}"


def _layout(fig, title, metric, **extra):
    fig.update_layout(
        title=dict(text=title, font=dict(size=16)),
        margin=dict(t=80, l=10, r=10, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0),
        **extra,
    )
    return fig


def trend_figure(series, measure, metric, start, end, show_intervals=True, where=None):
    """Line chart: `series` is a list of (location, trend table, colour)."""
    fmt = _value_format(metric)
    single_year = start == end
    fig = go.Figure()
    for loc, t, colour in series:
        if show_intervals and not single_year:
            fig.add_trace(go.Scatter(
                x=list(t["year"]) + list(t["year"][::-1]),
                y=list(t["upper"]) + list(t["lower"][::-1]),
                fill="toself", fillcolor=transparent(colour, 0.15),
                line=dict(width=0), hoverinfo="skip",
                showlegend=False, legendgroup=loc,
            ))
        fig.add_trace(go.Scatter(
            x=t["year"], y=t["val"], name=loc, legendgroup=loc,
            mode="markers" if single_year else "lines",
            line=dict(color=colour, width=2), marker=dict(color=colour, size=9),
            error_y=dict(type="data", symmetric=False,
                         array=t["upper"] - t["val"], arrayminus=t["val"] - t["lower"],
                         color=colour, thickness=1.5, width=6,
                         visible=show_intervals and single_year),
            customdata=t[["lower", "upper"]],
            hovertemplate=(f"{loc}: %{{y:{fmt}}} (95% UI %{{customdata[0]:{fmt}}} to "
                           f"%{{customdata[1]:{fmt}}})<extra></extra>"),
        ))
    when = str(start) if single_year else f"{start} to {end}"
    return _layout(
        fig, _title(measure, metric, when, where), metric,
        hovermode="x unified", showlegend=len(series) > 1,
        xaxis=dict(title="Year", tickformat="d", showgrid=False),
        yaxis=dict(title=METRIC_LABELS[metric].capitalize(), rangemode="tozero",
                   tickformat=",", separatethousands=True),
    )


def compare_figure(table, measure, metric, year):
    """Horizontal bars, highest at the top, with 95% uncertainty intervals."""
    fmt = _value_format(metric)
    colour = palette()[0]
    fig = go.Figure(go.Bar(
        x=table["val"], y=table["location"], orientation="h",
        marker=dict(color=colour), width=0.6,
        error_x=dict(type="data", symmetric=False,
                     array=table["upper"] - table["val"],
                     arrayminus=table["val"] - table["lower"],
                     color="#898781", thickness=1.5, width=5),
        customdata=table[["lower", "upper", "rank"]],
        hovertemplate=(f"Rank %{{customdata[2]}}: %{{y}}<br>%{{x:{fmt}}} "
                       f"(95% UI %{{customdata[0]:{fmt}}} to %{{customdata[1]:{fmt}}})"
                       "<extra></extra>"),
    ))
    return _layout(
        fig, _title(measure, metric, str(year)), metric, showlegend=False,
        height=max(260, 70 + 45 * len(table)),
        xaxis=dict(title=METRIC_LABELS[metric].capitalize(), rangemode="tozero",
                   tickformat=",", separatethousands=True),
        yaxis=dict(autorange="reversed", title=None),
    )


def percent_change_figure(table, measure, metric, location):
    """The start and end values, each with its 95% uncertainty interval."""
    fmt = _value_format(metric)
    colour = palette()[0]
    ends = table[table["item"].isin(["Start", "End"])]
    years = [str(y) for y in ends["year"]]
    fig = go.Figure(go.Scatter(
        x=years, y=ends["val"], mode="lines+markers",
        line=dict(color=colour, width=2, dash="dot"), marker=dict(color=colour, size=10),
        error_y=dict(type="data", symmetric=False,
                     array=ends["upper"] - ends["val"], arrayminus=ends["val"] - ends["lower"],
                     color=colour, thickness=1.5, width=8),
        customdata=ends[["lower", "upper"]],
        hovertemplate=(f"%{{x}}: %{{y:{fmt}}} (95% UI %{{customdata[0]:{fmt}}} to "
                       f"%{{customdata[1]:{fmt}}})<extra></extra>"),
    ))
    return _layout(
        fig, _title(measure, metric, f"{years[0]} and {years[1]}", location), metric,
        showlegend=False,
        xaxis=dict(title="Year", type="category"),
        yaxis=dict(title=METRIC_LABELS[metric].capitalize(), rangemode="tozero",
                   tickformat=",", separatethousands=True),
    )




ANALYSIS_NAMES = {"trend": "Trend over time", "compare": "Compare places",
                  "percent_change": "Percent change between two years"}

REFUSAL_MESSAGES = {
    "forecast": "This asks for a forecast or prediction. The data only covers "
                "{first}–{last}, and this app does not make predictions.",
    "causal": "This asks why something happened or what caused it. The data shows "
              "how much COPD there is, not the reasons behind it.",
    "outside_data": "This needs something that isn't in the data, such as another "
                    "place, disease, sex or age group.",
    "not_an_analysis": "This isn't a request for COPD figures that the app can provide.",
}

EXPLANATION_LIMIT = 300


def short(text, limit=EXPLANATION_LIMIT):
    """Trim long text for display at a word boundary."""
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "…"


# These run when a button is pressed, before Streamlit redraws the page.
# They only record what to ask; the page then asks and stores the result in
# session_state, so it survives every later rerun of the page.

def _submit_question():
    st.session_state["pending_question"] = st.session_state.get("question_text", "")


def _choose_option(original_question, option):
    st.session_state["pending_question"] = f"{original_question}\nClarification: {option}"


APPROVED_ANALYSES = {"trend": trend, "compare": compare, "percent_change": percent_change}


def _ask(question, data):
    """Ask, check, and (if approved) run. The outcome is stored, so reruns don't repeat it."""
    if not question.strip():
        return {"question": question, "notice": "Please type a question first."}
    with st.spinner("Asking Claude..."):
        try:
            form = route(question, data)                       # the router only asks
            checked = check_form(form, question.strip(), data)  # the validator only checks
        except LLMError as e:
            return {"question": question, "error": str(e)}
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
        # The model then describes the computed table; code checks its wording.
        with st.spinner("Writing the briefing..."):
            try:
                text = write_briefing(outcome["result"], checked.assumptions)  # only asks
                check_briefing(text, outcome["result"])                        # only checks
                outcome["briefing"] = text
            except (LLMError, BriefingError) as e:
                outcome["briefing_problem"] = str(e)
    return outcome


def _form_rows(r):
    p = r.parameters
    rows = [("Analysis", ANALYSIS_NAMES[r.analysis]), ("Measure", p["measure"]),
            ("Metric", METRIC_LABELS[p["metric"]].capitalize())]
    if r.analysis == "compare":
        rows += [("Locations", ", ".join(p["locations"])), ("Year", str(p["year"]))]
    else:
        rows += [("Location", p["location"]),
                 ("Years", f"{p['start_year']} to {p['end_year']}")]
    return rows


def _show_assumptions(assumptions):
    if assumptions:
        st.markdown("**Assumptions**\n" + "\n".join(f"- {a}" for a in assumptions))
    else:
        st.markdown("**Assumptions:** none.")


def _show_briefing(outcome):
    if "briefing" in outcome:
        with st.container(border=True):
            st.markdown("**Briefing**")
            st.markdown(outcome["briefing"].replace("$", r"\$"))
            st.caption("Written by Claude from the result table below only. Every number "
                       "in it was checked against that table.")
    elif "briefing_problem" in outcome:
        st.caption(f"No written briefing this time ({outcome['briefing_problem']}). "
                   "The chart and table below are unaffected.")


def _show_analysis(r, analysis_result, outcome):
    """Briefing, chart, headline (percent change only) and table for an approved analysis."""
    p, table = r.parameters, analysis_result.table
    st.subheader(analysis_result.description)
    _show_briefing(outcome)

    if r.analysis == "trend":
        fig = trend_figure([(p["location"], table, palette()[0])], p["measure"],
                           p["metric"], p["start_year"], p["end_year"], where=p["location"])
    elif r.analysis == "compare":
        fig = compare_figure(table, p["measure"], p["metric"], p["year"])
    else:
        rows = table.set_index("item")
        unit = "" if p["metric"] == "number" else " per 100,000"
        st.markdown(
            f"**{rows.loc['Percent change', 'val']:+.1f}%** from {p['start_year']} to "
            f"{p['end_year']} (from {_fmt_number(rows.loc['Start', 'val'], p['metric'])} to "
            f"{_fmt_number(rows.loc['End', 'val'], p['metric'])}{unit})."
        )
        fig = percent_change_figure(table, p["measure"], p["metric"], p["location"])
    st.plotly_chart(fig, width="stretch")
    if p["metric"] == "age-standardised rate":
        st.caption(AGE_STANDARDISED_CAPTION)

    st.dataframe(display_table(table, p["metric"]), hide_index=True,
                 width="stretch")
    for note in analysis_result.notes:
        st.caption(note)


def _show_result(result, data):
    st.markdown("**You asked:**")
    st.text(result["question"])

    if "notice" in result:
        st.info(result["notice"])
        return
    if "error" in result:
        st.error(f"**Could not ask Claude.** {result['error']}")
        return
    if "rejected" in result:
        st.warning(
            "**Refused: Claude's answer did not pass the checks, so nothing was run.** "
            "Try rephrasing the question."
        )
        st.markdown(f"**Problem found:** {result['rejected']}")
        return

    r = result["route"]
    if r.action == "run_analysis":
        st.success(f"Claude chose an analysis: **{ANALYSIS_NAMES[r.analysis]}**")
        if r.explanation:
            st.caption(short(r.explanation))
        with st.expander("The filled-in form and assumptions"):
            st.table(pd.DataFrame(_form_rows(r), columns=["Setting", "Value"])
                     .set_index("Setting"))
            _show_assumptions(r.assumptions)
        _show_analysis(r, result["result"], result)

    elif r.action == "refuse":
        first, last = int(data["year"].min()), int(data["year"].max())
        st.warning("**Claude declined to run an analysis.** "
                   + REFUSAL_MESSAGES[r.refusal_reason].format(first=first, last=last))
        if r.explanation:
            st.markdown(f"**Claude's note** (it may suggest something you could ask "
                        f"instead): {short(r.explanation)}")
        if r.assumptions:
            with st.expander("How Claude read the question"):
                _show_assumptions(r.assumptions)

    else:  # clarify
        st.info(f"**Claude needs one more detail.** {r.clarification_question}")
        columns = st.columns(len(r.clarification_options))
        for i, (column, option) in enumerate(zip(columns, r.clarification_options)):
            column.button(option, key=f"clarify_{i}", on_click=_choose_option,
                          args=(result["question"], option), width="stretch")
        if r.assumptions:
            with st.expander("How Claude read the question"):
                _show_assumptions(r.assumptions)


def ask_tab(data):
    st.text_area(
        "Your question", key="question_text",
        placeholder="For example: How has the COPD death rate in Scotland changed since 2000?",
    )
    st.button("Ask", key="ask", on_click=_submit_question)

    pending = st.session_state.pop("pending_question", None)
    if pending is not None:
        st.session_state["ask_result"] = _ask(pending, data)

    result = st.session_state.get("ask_result")
    if result:
        _show_result(result, data)


def footer(data):
    st.divider()
    info = load_info()
    first, last = int(data["year"].min()), int(data["year"].max())

    if info is None:
        st.warning(
            "**Data provenance not recorded.** There is no description file for "
            "this data (data/gbd_copd_v1.json), so it cannot be confirmed that "
            "these are real GBD estimates."
        )
        info = {}
    elif info.get("synthetic") is not False:
        st.error(
            "**⚠ SYNTHETIC DATA.** These are not real estimates. "
            "Do not use them for decisions or quote them."
        )

    source = info.get("source", "unknown source")
    version = ", ".join(v for v in [info.get("gbd_round"), info.get("file_version")] if v)
    st.caption(
        f"**Data source:** {source}. **Version:** {version or 'unknown'}. "
        f"**Years:** {first}–{last}."
    )
    if info.get("citation"):
        st.caption(f"**Citation:** {info['citation']}")


# ---------------------------------------------------------------- page

st.set_page_config(page_title="COPD burden briefing", layout="centered")
st.title("COPD burden briefing")

try:
    data = get_data()
except DataFileError as e:
    st.error(f"The data could not be loaded. {e}")
    st.stop()

explore, ask = st.tabs(["Explore the data", "Ask a question"])
with explore:
    explore_tab(data)
with ask:
    ask_tab(data)

footer(data)
