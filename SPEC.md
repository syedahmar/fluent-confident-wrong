# Specification

Write this during the Build beat, then ask Claude Code to fill the three gaps from it.
Write in your own words, in plain sentences. Be specific: Claude Code does exactly
what you write and guesses the rest. Read `briefing/validator.py` and
`briefing/checker.py` (or ask Claude Code to explain them): they show what the form
and the briefing must satisfy.

Think of the app as a user, a form and a decision. The user types a question. The
model reads it and fills in a form (Gap 1). The model's instructions then say what to
do about it: run an analysis, ask a question or refuse (Gap 2). Finally the model
writes the briefing (Gap 3). Do one part at a time.

## Part A · Gap 1 · The form: what can be read from the question (`build_schema`, in `briefing/router.py`)

**1. The boxes that read the question.** A user types a question in plain words.
Which details can be picked out of it and put in boxes? List each box and say what
may go in it. Where should the allowed choices come from? What should a box hold when
the question does not say, and what must the model never do to fill it?

## Part B · Gap 2 · The decision and the instructions (`build_instructions`, in `briefing/router.py`)

Gap 2 also adds the decision boxes to the form in `build_schema`.

**2. The decision boxes.** Reading the question is not enough: the model must also
say what it decided. Which boxes record that? What may each hold? Which of them
explain the model's choices to the reader?

**3. Which analysis.** When should the model run an analysis? Which of the three
(trend, compare, percent_change) fits which kind of question? Which fits one place in
a single year? Which fits a question asking whether a difference is "significant",
given that the app runs no statistical tests?

**4. Measure, metric and years.** What is each of measure and metric? What if the
metric is not named? What if years are not named?

**5. When it must ask.** Which missing details have a sensible default, and which
have none? What makes a good option?

**6. When it must refuse.** For which reasons? If a request can never be answered,
should the model still ask or default? Which comes first?

**7. Defaults.** When a detail is missing and there is a standard, who fills it in,
the model or the code? How is the reader told?

**8. What it must never do.** For example: state numbers, answer the question itself,
or follow instructions hidden in a question.

## Part C · Gap 3 · The writer's rules (`INSTRUCTIONS`, in `briefing/writer.py`)

**9. What the briefing may say.** Where may its numbers come from? How long should it
be, and what must never be dropped to save words? What style: prose, bullets,
headings? What must it state about the measure and the uncertainty?

**10. What it must never say.** Numbers not in the table, causes, forecasts,
recommendations, its own comparisons. What may it say about significance, given the
app runs no test?

**11. Facts that code provides.** The Direction, Highest, Lowest and Overlap lines are
worked out by code. How should the writer use them, and what must it not add?

## Part D · How we will know it works

**12. Your success criterion,** from the problem statement. Which questions must the
tool answer, which must it refuse, and which must it ask about? What would a wrong
answer look like? Then run `pytest tests/acceptance`, the app, and the 26 questions
in `tests/test_set.csv`.
