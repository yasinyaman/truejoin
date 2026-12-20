# 16. Dashboards come from a profile that discovery proposes and a person certifies

- Status: Accepted
- Date: 2026-12-19

## Context

People want dashboards from a database they already have, with as little work
of their own as possible. Apache Superset draws dashboards well and, through
its own MCP service, a model can already create charts in it. What a model
cannot know is what to draw: which table holds the events that matter, which
rows of it count, how an amount becomes the company's currency.

Getting that wrong is not cosmetic. On an Odoo 19 with its sample data, the
sum of order amounts with no condition is 34,870.50; the figure Odoo's own
report gives is 27,660.50, because quotations and drafts do not count. On an
ERPNext 15 the same mistake gives 398,752 for 373,000. One sales dashboard,
built once and bound to each schema by a definition written by hand, matched
both products' reports. The same dashboard, two schemas with nothing in
common: what differs is the definition, and the definition is the hard part.

Writing it by hand for every schema is the manual work to be removed. Leaving
it to a model at publishing time is the mistake ADR 13 exists to prevent.

## Decision

A **profile** says how one kind of table is read: its fact table, the joins
from it, the rows that count, and which expression plays which role (a date,
measures, dimensions). **Discovery** proposes a profile; a person certifies
it; a certified profile is **stored** and applied again wherever the same
schema is met; a dashboard is published only from a certified profile.

1. **It lives in Truejoin and talks to Superset over HTTP.** The catalog,
   sign-in, the audit trail and the CLI are here already. Superset pins a
   different sqlglot, so the two never share an environment.
2. **The dataset is a virtual one by default**: the profile's SELECT is kept
   in Superset and nothing is created in the database. No DBA step. A view
   (`--mode view`) is the stricter choice, for a site that will not let
   Superset's account read the tables themselves.
3. **A database connection Superset already has is used**; one is made only
   when there is none. Superset needs the password again on every import of a
   connection, and a second connection of the same name is refused.
4. **Evidence before questions, in this order**: the declared schema (keys,
   types, comments); the data's own shape (cardinality, nulls, value
   overlap); Truejoin's own **approved** catalog (a relationship it verified
   links tables the database declares no key between, checked against this
   data again, and its tables' names title the breakdowns; a draft is not
   read); reconciliation (do the lines add up to their header: this tells
   the direction of a currency rate and a missing condition); the views and
   the query history the database holds; a model, which picks among
   candidates and never writes SQL; and last, a person. Every part of a
   profile says which of these it came from.
5. **The gate stays.** Nothing is published from a profile nobody certified.
   Little manual work is not no review: which rows count is a question the
   data shows the options for and cannot answer.
6. **A certified profile's measures go into the catalog as drafts**, so a
   dashboard and an agent asking through MCP are held to one definition.
7. **A column labelled as personal data is never a dimension.**
8. **Identity is a uuid5** of the installation, the database and the object;
   never the pattern's version, and a connection's never depends on the
   pattern. Publishing again changes what is there instead of adding a copy.

A profile is keyed by a **fingerprint** of the tables, columns and type
families it touches: no database name, no row. The same schema met again
takes the profile as a draft, runs the checks on its own data, and needs one
approval and no question. A profile that came from outside is a draft.

## What Truejoin's rules do not cover

**Superset reads the database itself.** Row rules, masks and the audit trail
of this server do not apply to what a dashboard shows or to who opens it.
What Truejoin controls is what the dataset is: which tables, which rows,
which columns, and that no column labelled personal is among them. A site
that needs per-reader rows on a dashboard sets them in Superset.

## What was tried

- One bundle through Superset 6.1.0's `POST /api/v1/assets/import/`,
  published twice: no copy the second time; the figures equal to each
  product's own report, with a view and with a virtual dataset.
- An import with no CSRF token answers 200 with a sign-in page and writes
  nothing: the body is checked, then the objects are read back.
- A dashboard edited by hand is overwritten by the next import without a
  word, and Superset's "managed externally" mark does not stop an edit
  through its API: a publish compares what is there with what it last wrote.
- A chart dropped from a bundle stays in Superset; a failed import can leave
  a connection behind: a publish validates everything first and removes what
  it no longer publishes.

The measurements, and what they do not show, are in
`docs/plans/dashboards/ANALIZ.md`.

## Consequences

- The measure of success is two numbers reported together: whether the
  figures match a referee, and how many decisions a person was asked for.
  The budget written before any discovery code: one approval and at most
  three questions for a fact table.
- Discovery code names no product: no table, column or word of a particular
  application. Odoo and ERPNext are schemas the system is tested on, not
  things it knows; a test holds the code to that.
- Where a schema has no header to reconcile against and no product report,
  nothing referees the figures, and the approval screen says so.
- Discovery has to see the whole schema; serving keeps to
  `options.included_tables`. The two read the same database with different
  eyes, and discovery never widens what is served.
- The first schemas were seen while the first rules were written. They test
  that the pipeline is right; whether discovery generalises is measured on
  schemas set aside before its rules exist.
