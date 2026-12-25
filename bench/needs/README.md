# Is a request read right?

A person writes what they want a dashboard to tell them; a model matches it to
a menu worked out from the data (ADR 18). This folder is the yardstick, and it
was written on 2026-12-21, **before** any of that code.

- `seen.yaml`: twenty requests to develop with, over the `odoo` world
  (`tests/dashboards/fixtures/`) and the demo's schema (`scripts/dashboard-demo/satis.sql`).
- `aside.yaml`: ten requests over the `erpnext` world. Not to be read while
  developing; run **once**, when the prompt is frozen. Then they are spent.
- `thresholds.yaml`: what the matching is held to.

Each request lists the `needs` it states, the `filters` a value in it calls
for, and what is `open`: a part that needs a definition (`define`) or that the
data cannot answer (`why`, one of ADR 18's reasons). A need with no `grain`
takes any. `vocabulary` maps the names used here to a role of the world's
profile, or to a `table.column` of the demo's schema.

`tests/dashboards/test_needs_bench.py` holds the files to their own rules.

`python -m bench.needs.run --provider P --model M` runs the product's own
matching over `menus/` (the menus the walk offers for these worlds, taken from
it; the demo's from its database with its approved catalog, in Turkish) and
holds it to the thresholds. `names.yaml` says what a menu calls the words of
`vocabulary`. The `erpnext` menu is taken as on 2026-04-15, when its fixture's
rows are current: today none of its months could be compared.

## Results

**With `change` lines, 2026-12-21, Claude Sonnet: met, on both sets.** Answered
by fresh agents, as below; three runs, the same lines in each.
`results/seen-sonnet-2026-12-21-b.json`, `results/aside-sonnet-2026-12-21.json`:

| | Asked for | Seen (20) | Set aside (10) |
|---|---|---|---|
| Needs found | 85% | 100% | 90% |
| Ticked lines right | 80% | 100% | 90% |
| Open parts said | 90% | 100% | 100% |
| Answered wrongly | 0 | 0 | 0 |
| Unreadable | 0 | 0 | 0 |

- Between this and the runs below, the menu got its `change` lines and the
  prompt one rule about them.
- The set aside was run after the prompt was frozen; its menu and `names.yaml`
  were written from its vocabulary alone. It is now **spent**.
- The miss is a06, in all three runs: "are sales to Europe rising from month to
  month" was given last month against a year before, not the line per month.
  The new rule causes it (it says up or down is never a line per period). It is
  left as it is: a prompt changed for a06 would have no unseen requests to be
  measured on. Change it when there are new ones.

**Before `change` lines, seen, the same day: not met.** No model could be reached from
the machine, so each run's prompts were answered by a fresh agent that was
given them and nothing else (`--replay`); that is not the model at temperature
0 over its API. `results/seen-sonnet-2026-12-21.json`:

| | Asked for | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|
| Needs found | 85% | 82% | 86% | 86% |
| Ticked lines right | 80% | 100% | 100% | 100% |
| Open parts said | 90% | 100% | 100% | 100% |
| Answered wrongly | 0 | 0 | 0 | 0 |
| Unreadable | 0 | 0 | 0 | 0 |

- Three of the twenty-two needs compare two periods (`change`), and no line
  did that yet, so 86% is the most any model could find. All three were said
  to be unanswered.
- s15 ("the chain stores' share") was read differently in one run: it asked
  what counts as a chain store. The model is told no value, so it cannot know
  that the segment holds one.
- A first run, before these three, found 77%: "sells much and earns much" got
  one table for two rankings. One rule of the prompt was made plainer for it.
  These are requests to develop with, so that is allowed, and the three runs
  above are no evidence beyond them.

**What this is worth.** All thirty were written by the author of the design,
who knows its six kinds of question. Setting ten aside is a matter of
procedure, not of ignorance. Requests from real users would be a better test
and should replace these when there are any. Thirty is also few: one request
is about three points.
