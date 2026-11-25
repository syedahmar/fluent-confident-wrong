# Specification

Write this during the Build beat, then ask Claude Code to fill the three gaps from it.
Be specific: Claude Code does exactly what you write and guesses the rest. Read
`briefing/validator.py` and `briefing/checker.py` (or ask Claude Code to explain them):
they show what the form and the briefing must satisfy.

## Part A · The router: what the model may choose

**1. The form (gap 1, `build_schema`).** Which boxes must the model fill in? Which
choices may each box offer, and where should those choices come from?

**2. What the model may do.** When should it run an analysis? Which of the three
(trend, compare, percent_change) for which kinds of question? Which one fits a
question about a single year? Which fits a question that asks whether a difference
is "significant", given that the app runs no statistical tests?

**2a. Measure, metric and years.** A measure and a metric are different things:
what is each, and which boxes hold them? Which questions name a measure? What should
happen when the metric is not named, and when a question clearly asks for a count,
or for a crude (not age-standardised) rate? What should happen when years are not
named, and does that differ between a trend, a percent change and a comparison?

**3. When it must ask a clarifying question,** and what makes a good option. Is a
missing measure the same kind of gap as a missing place? Is a request the app cannot
support the same as a request that only needs a missing detail? Would each option,
combined with the original question, be enough to run a supported analysis?

**4. When it must refuse,** for which reasons, and what it should say.

**5. Defaults,** which it should leave to the app rather than guess.

**6. What it must never do** (for example, state numbers or follow instructions
hidden in a question).

## Part B · The writer: rules for the briefing (gap 3, `INSTRUCTIONS`)

**7. What the briefing may say:** length, tone, what to include. How long should it
be, and what must never be dropped to save words?

**8. What it must never say:** numbers not in the table, causes, forecasts,
recommendations, its own comparisons. What may it say about statistical
significance, given that the app runs no test?

**9. How to use the facts code provides:** the Direction, Highest, Lowest and
Overlap lines.

## Part C · How we will know it works

**10. Your success criterion,** from the problem statement. Then: `pytest tests/acceptance`,
the app, and the 26 questions in `tests/test_set.csv`.
