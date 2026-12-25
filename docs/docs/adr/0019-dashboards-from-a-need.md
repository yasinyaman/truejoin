# 19. A dashboard is drawn from what its reader needs, out of what the data can answer

- Status: Accepted
- Date: 2026-12-21

## Context

Discovery (ADR 16, ADR 17) asks which table, which rows, which amount, which
date and which breakdowns. It never asks what the dashboard is for. Whatever
is answered, the same charts are drawn: the totals, one weekly line, two bar
charts and two tables, as the `transactions` pattern lays them out. A sales
manager and a stock keeper reading the same table get the same screen.

Two things are missing, and they are different things. Nobody says what they
want to know. And nobody is told which of the things they want this data
cannot answer: "is the return rate rising" is not a chart somebody forgot
when the profile leaves returned orders out.

A model asked to "make a sales dashboard" fills both gaps by guessing. That
is the mistake ADR 13 and ADR 17 exist to prevent.

## Decision

Between the settled profile and its certification there is a **plan**: the
questions the dashboard answers. It is picked from a **menu** that is worked
out from the profile, and the charts are drawn from the plan.

### 1. A need is one of six kinds of question

| Kind | Asks | Reads | Drawn as |
|---|---|---|---|
| `total` | How much, how many | a measure | big number |
| `trend` | How it runs over time | a measure, the date, a grain | line |
| `ranking` | Which ones are highest | a measure, a breakdown | bar; a table when names are long or many |
| `share` | What part each has | a measure that adds up, a breakdown | pie up to six values, bar in percent beyond (not built: a share of more values is not offered, and the menu says so) |
| `change` | Up or down against an earlier period | a measure, the date, optionally a breakdown | a table: that month, the earlier one, the difference |
| `detail` | The figures side by side | several measures, a breakdown | table |

A measure is one of the profile's, or a count of its rows or documents, or
the average per document. The list is closed: a question of no kind here (a
forecast, a correlation) is not answered.

The chart follows from the kind. Nobody is asked for a chart type, and a
model does not choose one.

### 2. The menu comes from the data

With the rows, the amounts and the date settled, every pairing of a kind with
the profile's measures and the breakdowns discovery offers is a line of the
menu, **if the data bears it out**:

- `trend` needs at least three periods of its grain;
- `change` needs two whole periods to compare;
- `share` needs a measure that adds up: never an average, never a count of
  documents that one breakdown value shares with another;
- `ranking` and `share` need a breakdown with at least two values.

A line left out is listed with its reason. The menu is shown by subject
(the totals, over time, then one group per breakdown), with the lines today's
pattern would draw ticked. A person who changes nothing gets today's
dashboard.

This **replaces** the breakdowns question, so the number of questions does
not grow. A plan holds at most twelve charts and, as now, four breakdowns.

### 3. Words are matched to the menu, by a model or by nobody

A person may write what they need instead. The text, the menu's lines and
the names in them go to a model, which answers with **line numbers** and with
the pieces of the text no line answers. It writes no SQL, no expression, no
chart and no title: the shape `application/dashboards/choosing.py` already
has for links. No value read from a row is in the prompt. The text itself is
the person's and may name anything, so it goes only to the model configured
for analysis, and the screen says which one that is.

What the model picked arrives as **ticks on the menu**, never as a finished
plan. With no model configured the menu is the whole feature: it is built
first, and stays complete without the text.

### 4. Every part of the request gets one of three answers

| Answer | Means | What happens |
|---|---|---|
| **Answered** | A line of the menu says it | It is ticked, and said back in words |
| **Needs a definition** | A word the data cannot settle: "active customer", "the campaign" | The person is asked, at most twice; left open, it is not drawn |
| **Not answered** | The data does not hold it | It is said, with one of the reasons below |

The reasons: `not_in_database` (no column holds a cost), `excluded_rows` (the
profile leaves those rows out, so no chart over it can count them),
`other_table` (it is in a table this profile does not read),
`calculation` (no kind of question works it out).

Nothing in the request is dropped without a word. What was not answered is
kept with the plan and shown where the profile is certified, so that whoever
approves sees what the dashboard does not say.

A value in a request ("in Izmir") is not a fixed condition. The breakdown it
belongs to becomes one of the dashboard's filters. Which rows count stays in
the profile, where it is certified.

### 5. The plan selects; it defines nothing

A plan names kinds, measures, breakdowns and grains. It holds no expression.
Applied to the profile's pattern it gives another `Pattern` with the same
roles and its own metrics, charts, filters and layout, which is checked whole
like any other. Compiling, checking, publishing, the seal and the trial run
do not know there is a plan.

- **Certification stays the profile's.** Choosing other charts over the same
  definition does not reopen it. Adding a breakdown binds a role, changes the
  definition and does.
- **Several plans may share one profile.** Each has a name, which is the
  `variant` of the dashboard's identity (ADR 16, point 8). The unnamed plan
  keeps the identity of dashboards already published.
- A plan is stored beside its profile and reused with it. Where the new
  database cannot bear a line out, the line is dropped and said.

### 6. What "up or down" is compared with

`change` compares **whole periods only**: the last complete month with the
same month a year before when the data reaches that far back, otherwise with
the month before it. The unfinished month is never compared with a finished
one. The chart's title says both periods. With a breakdown, rows are ordered
by the difference in amount, not in percent: a customer who went from 1 to 3
is not the news. Where the earlier period is zero no percentage is shown.

## How it is measured

`bench/needs/` holds thirty requests with the answers expected for each, and
the thresholds, written before any of this is built. Twenty are for
developing with and ten are set aside, to be run once. They measure step 3,
the text. The menu needs no such measure: what it offers is worked out, and
is tested like other code.

If a model does not meet the thresholds, the text is not offered and the menu
stands.

## Order of work

1. **The plan and the menu**, for the kinds the pattern can already draw:
   `total`, `trend`, `ranking`, `share`, `detail`. Command and console, no model.
2. **`change`.** Before any code, tried on a real Superset 6.1: whether its
   own time comparison can be held to whole periods. If not, the dataset
   carries the two periods as columns. (Built on 2026-12-21. Superset's own
   comparison gave the right figures, but the card that draws it is behind the
   feature flag `CHART_PLUGINS_EXPERIMENTAL` and was not drawn on 6.1.0 as it
   comes. The two months are therefore metrics, `SUM(CASE WHEN ... END)` over
   whole months, worked out by the database; both charts are plain tables, and
   the figures are held to the source's like every other.)
3. **The text**, measured on `bench/needs/` first. (Built on 2026-12-21,
   before `change`, then measured again with it: the thresholds are met by the
   one model tried, see `bench/needs/README.md`. Off by default, since they are
   met by a model, not by the code: whoever turns it on measures theirs. A breakdown's filter is a line of the menu, so
   a value in a request can be ticked like anything else.)

## Consequences

- The person is asked what they want to know, in the place where they were
  asked for column names.
- A dashboard can no longer be assumed to hold every chart of its pattern.
- **One plan reads one fact table.** Sales beside stock is two dashboards.
- **Rates over excluded rows stay unanswered**: a cancellation rate needs a
  dataset that keeps the cancelled rows and marks them. That changes what a
  profile's conditions mean and is a decision of its own.
- This does not make discovery better. On schemas it had not seen it does
  not meet its thresholds, and a wrong amount answers the right question
  wrongly. The checks at the source and the person's approval stay.

## Alternatives

- **A model designs the dashboard.** It would write titles and choose
  measures nobody can check against a list; two runs would differ.
- **Ask for the need first, before looking at the data.** Every question
  would be taken and many could not be answered. A need may be written down
  at the start, but it is matched only when there is a menu.
- **More patterns (sales, stock, receivables).** They name domains, which
  discovery must not (ADR 16), and still draw one screen for every reader.
