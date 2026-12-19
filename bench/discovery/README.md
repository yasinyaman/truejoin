# Is a profile discovered right?

Discovery proposes a profile for a database it has never seen (ADR 16). This
folder is the yardstick, and it was written **before** any discovery code:

- `worlds.py`: a world is a schema and rows written by hand in a product's own
  dialect, the profile that reads it right, and figures worked out by hand
  (`expected.yaml`), including the wrong figures each trap gives.
- `score.py`: compares a proposal with the hand-written profile **by the rows
  they read**, not by their text, and applies the thresholds.
- `thresholds.yaml`: what discovery is held to. Written on 2026-12-19; not
  tuned afterwards. `tests/dashboards/test_discovery_bench.py` pins the values.
  Amended once, on 2026-12-20, before the held-out worlds were run and with
  the owner's approval: **breakdowns are measured by themselves**. Which four
  breakdowns a dashboard shows is a choice the data does not settle, so an
  expected breakdown counts when it is among the first twelve offered (the
  profile's own first; one listed under another as putting the same rows
  together shares its place). The date and the measures are still held to
  being right, and the joins they need to being found.
- `heldout/`: three worlds discovery is not developed against.

## Seen and held out

| World | Dialect | Where | What it is like |
|---|---|---|---|
| odoo | PostgreSQL | `tests/dashboards/fixtures/` | status as text, rate divides, names kept as JSON per language |
| erpnext | MySQL | `tests/dashboards/fixtures/` | no foreign keys, spaces in names, one child table for every parent kind, rate multiplies |
| northwind | PostgreSQL | `heldout/` | line has no id, no line total (price x quantity x discount), no status, no order total |
| dolibarr | MySQL | `heldout/` | table prefix, `fk_*` keys, status as a number, amounts in two currencies, a second document of the same shape |
| logo | SQL Server | `heldout/` | numbered upper-case names, nothing in a name says what it points at, a document kind that flips the sign, purchases beside sales |

The seen worlds are also real installations (Odoo 19 with ~600 tables, ERPNext
15 with ~700): ranking a fact table among eleven tables proves little, so the
seen schemas are scored on those too.

**The held-out rule.** Discovery code, its tests and its tuning do not read
`heldout/`. A test fails if any file but the answer-sheet check and the Phase 4
runner names it. They are run once, when discovery is frozen.

**What "held out" is worth here.** The worlds were written by the same author
as the discovery to come, so the hold-out is one of procedure, not of
ignorance. They are small (8 to 11 tables). The `logo` names follow a
convention as remembered, not a vendor's file, and that world has only been
run transpiled to DuckDB (there is no SQL Server here); `dolibarr` also ran on
MariaDB. Each world's figures were worked out by hand first and matched on
the first run.
