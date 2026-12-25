# 18. A flow is drawn from a definition that discovery proposes and a person certifies

- Status: Accepted
- Date: 2026-12-22

## Context

People want to see how things move through a business from the data they
already have: an order becoming a delivery and an invoice, a lead becoming a
customer. They want the picture to show where things wait now, to change as
the data does, and to lead to the dashboards ADR 16 publishes.

The parts are here. The catalog holds the tables and what links them.
Discovery finds a document's state, its date and its lines, and asks what the
data cannot show (ADR 17). What is not here is the chain: discovery reads one
fact table at a time, and a relationship joins two tables of one database.

Three things about a flow cannot be taken from a picture of the schema. A
table that keeps only today's state holds no record of what moved. What
counts as late is not in the data. And a picture that changes by itself when
a new value turns up is a definition nobody approved, which ADR 13 exists to
prevent.

The console is plain JavaScript with no build, under a policy of same-origin
scripts and styles; callers sign in with a header; the server is one process.
Those decide what a screen here can be made of.

## Decision

A **flow definition** says which objects move, how they are linked, and where
the moment an object enters each stage is read from. Discovery proposes one;
a person certifies it; it is kept by fingerprint and recognised again, as a
profile is. Nothing is drawn from a definition nobody certified.

1. **The screen lives in Truejoin's console; Superset is where a stage is
   looked into.** Row rules, the audit trail and joins across databases are
   here. Superset reads one database with its own account.
2. **Where a stage's moment comes from is one of four kinds, and each stage
   says which**: several dates on one table; linked documents with a date
   each; a log of changes; or, where the data keeps only the present, counts
   Truejoin records itself from the day it starts. The last gives stock and
   net change and no durations, and the screen says so.
3. **Transitions are worked out, never written.** A definition names stages;
   what moved between them is an aggregate the source database answers.
4. **Figures are aggregated at the source on a schedule.** No table is loaded
   into the analytics store, and no change-capture is set up on the
   database: that would be the DBA step ADR 16 avoids. It can come later
   behind the same port.
5. **Live values travel as an event stream the console reads with `fetch`**,
   published in-process behind a port. A snapshot, then deltas with a
   sequence number; the server keeps no conversation.
6. **A token stands for a number of objects, not for a row.** The legend says
   how many. Nobody is followed across the screen, and a stage below a
   minimum group size shows no figure.
7. **What the definition does not know is shown as unknown, not added.** A
   state value or a link that turns up later is drawn apart, with its count,
   and becomes a question for whoever certifies.
8. **Layout is computed on the server and kept with the definition.** A new
   stage is placed among the old ones; the old ones stay where they were.
   No layout library is shipped. ELK, the one it was measured against, is
   under EPL-2.0 or GPL-3.0-or-later and is not used: only code under a
   permissive licence (Apache-2.0, MIT, BSD, ISC) goes into the package or
   the console's vendored files. dagre (MIT) is the fallback.
9. **Looking into a stage opens its dashboard in a frame, and Superset reads
   it through Truejoin as the person who opened it.** Superset connects to
   Truejoin with a driver, not to the database, so row rules, masks and the
   audit trail hold in a chart as they do in a query. Superset's result
   cache must be kept per user (`CACHE_IMPERSONATION` together with
   `impersonate_user` on the connection), and Truejoin tests that before it
   opens the path. How a person's identity reaches Truejoin from Superset is
   not decided: the trial stood in for it with a table of keys.
10. **The screen reads; it does not act.** Writing back to a database is a
    different product promise and a different decision.
11. **One object is followed, and counted once, wherever it stands.** A
    definition names it (`follows`), the other objects, the named links
    between them and each object's route to the followed one. An object
    counts when its own conditions hold; a document carries the followed
    object only when every object on its route counts. A dated stage is
    entered once, with the first document that counts; a log stage at every
    row that says so. A date only moves an object forward; only a log can
    take it back.
12. **A document shared by several followed objects is divided among them.**
    Each step along the route gives the next record the weight of the lines
    to it over the weight of all the lines of the record being left; a line
    weighs its share column, or 1. The part that leads to a record that does
    not count is nobody's, and is reported, not handed to the others.
13. **Every figure has a time.** An amount counts a document from its own
    date on; the median days and the late share take a window. Where a
    record has no date, the definition may name a related record to take it
    from; what has none anywhere is left out and counted beside the figure,
    never read as on time.

## What was tried

In a page served with the console's own policy, headless Chrome, two cores,
no GPU (`docs/plans/flows/spike/`; figures separate options, they are not
thresholds):

- Cytoscape adds an inline style element and ECharts' HTML tooltip sets
  inline styles: both violate the policy. ELK, dagre and a canvas-drawn
  ECharts do not.
- Laying out 1,000 nodes takes 2.5 to 4.5 seconds with ELK or dagre. Laying
  out again after one node was added moved 43 of 48 nodes that were already
  there (35 with ELK told the old positions).
- A plain layered layout in about eighty lines of Python came within 0 to 23%
  of ELK's edge crossings on six random layered graphs of 22 to 118 nodes, in
  under 4 ms. Edges that go back or skip a layer were not tried.
- 1,000 moving tokens hold 60 frames a second drawn as SVG and as canvas;
  at 5,000 both drop to between 37 and 49.
- An event stream read with `fetch` and the caller's key delivered every
  event; `EventSource` cannot send the key and is refused.
- A frame from another origin is blocked by the policy as it stands.

With Superset 6.1.0 in an environment of its own, reading the sample data
through Truejoin (`docs/plans/flows/spike/superset/`, evidence beside it):

- One saved chart gave 350.00 to a user held to one tenant's rows and 999.00
  to a user held to the other's, from the same SQL; a personal column came
  masked; a user Truejoin does not know was refused; each read is in
  Truejoin's audit trail under the reader's name.
- With Superset's result cache on and nothing else set, the second user was
  served the first user's rows. With `CACHE_IMPERSONATION` and
  `impersonate_user` both on, each got their own.
- The two cannot share a Python environment: Superset 6.1.0 needs
  `sqlglot<29` and `pyarrow<19`, Truejoin `sqlglot>=30` and `pyarrow>=25`.

With two worlds that hold chains of documents, one shaped like Odoo on
PostgreSQL and one like ERPNext on MySQL, thirteen traps and every figure
worked out by hand (`tests/flows/fixtures/`):

- Three definitions written by hand left nothing to guess once a definition
  named the followed object, the links and the routes
  (`docs/plans/flows/spike/format/`).
- Queries built from the definitions alone gave all 34 groups of hand
  figures. With one counting rule taken out at a time, 4, 19 and 5 of them
  came out wrong (`docs/plans/flows/spike/measures/`).
- Read without dividing, 5,400 billed was written as 8,400 across the leads;
  with the due date gone, two late payments read as in time; the stock of
  June 1 held an invoice of June 22. Divided, dated and windowed, 47 figures
  worked out by hand beforehand all came out
  (`docs/plans/flows/spike/decisions/`).
- The compiler built from those trials gives the same figures on DuckDB, on
  PostgreSQL 16 and on MySQL. Its SQL Server and Oracle text had been read
  back by a parser and had run on neither engine when this was decided. Since
  then the integration tests ask Oracle small cases worked out by hand; SQL
  Server's has still not run ([what each engine is asked](../flows.md)).

Not tried: embedding in a real Superset, carrying a person's identity from
Superset without a table of keys, the load of repeated aggregates on a
source database, discovery of a definition (every definition so far was
written by hand), and the screen itself.

## Added on 2026-12-22: stages on one day, and a log that repeats itself

The end review of phase A1 found two faults in how decision 11 was counted. "A
date only moves an object forward" was built as: a dated entry is dropped when a
further dated stage was entered *at or before* its moment, and what was left
stood in order of moment. A column that keeps only the day reads as midnight, so
an order invoiced and paid the day it was placed was counted as paid and nothing
else. And a log row that says the stage the object already stands in was counted
as entering it again.

Ten cases were worked out by hand, and then five ways of counting were tried on
them (`docs/plans/flows/spike/sameday/`, `evidence/sameday-trial.txt`): the way
built gave 5 of 10, the way chosen 10 of 10. The decision stands; how it is
counted changed:

- An entry is dropped only when a further dated stage was entered **before** it:
  by days where either keeps only the day, by moments where both have a time.
- An entry that keeps only the day stands right after the last timed entry of
  that day of an earlier stage, or at the day's start; ties go by the
  definition's order.
- An entry into the stage the object already stands in is no entry.

That a column keeps only the day is read from the value, a moment at exactly
midnight, so the definition's format and its digest are as they were and nothing
has to be certified again; the figures of a flow certified before change where
its data has such days or rows. The price is that a real moment at exactly
midnight is read as a day. Both worlds' figures are unchanged.

## Added on 2026-12-23: a mask closes the flows that read what it masks

The end check of phase A1 found that with masking on, nobody but an exempt role
could read any flow, the administrator's key included, and a flow over no masked
column no less than another. The refusal was of the caller; what is withheld
from them is columns.

Four rules were tried on the supply world against thresholds written first
(`docs/plans/flows/spike/masking/`, `evidence/masking-trial.txt`):

- Not counting masks at all gave 57 of 60 masked order amounts back to the cent,
  from the difference between one day's window and the next, with small groups
  held back all along.
- Refusing to certify a flow that reads a masked column goes stale: a column
  labelled later is served, and a role that may see the amount cannot have it.
- Refusing the caller, as built, was safe and closed what it need not.
- Refusing a caller the flows that read a column masked **for them**, at each
  read, met every threshold, and is what is built. Changing the masked values
  changed none of the figures it serves; it changed those of the flow it closes
  in three windows of three.

So the last word of the small-groups consequence below, "no row rule and no
mask", is to be read as: no row rule, and no mask on a column the flow reads.
Which columns those are is the compiler's own list, the one the fingerprint is
made of; which are masked is asked of the labels the table routes mask by, as
they are at that moment. Where a database has no labels a masked caller is
refused every flow. A caller with row rules is refused as before. Whoever
certifies a flow that a caller with no role will be refused is told so, and not
stopped.

Dashboards (ADR 16) still refuse any caller with a mask. That was not looked at.

## Added on 2026-12-23: a definition may tune how it is counted

Decision 11 fixed one way of counting for every flow. The owner requires that it
can be set by sector and by firm (requirement G28). What was at issue is how to
allow that without a certified figure ever changing under its reader, and
without letting anybody write a rule of their own.

- **A setting is part of the definition.** `rules` in the file, held to closed
  sets, and those that are not the default are in the digest: a flow that sets
  none has the digest it had, and a rule changed makes a draft. No expression, no
  code.
- **A value has figures worked out by hand first**, in both worlds, committed
  before the code. Seven settings were tried
  (`docs/plans/flows/spike/tuning/`, `evidence/tuning-trial.txt`) and the owner
  took six: `entry`, `backdated`, `days`, `due_day`, `grace_days`, `shared`.
- **Two were left out though they worked.** `shared: undivided` makes a known
  wrong total something to choose; `re_entry: counted` brings back the double
  counting the section of 22 December took away. Working days wait for a calendar.
- **A preset is where rules came from, not a link to them.** Certifying writes
  the resolved rules into the kept flow; the preset's name stays beside them,
  outside the digest, and is never looked up to read a figure.

Two settings on one record were worked out before the build as well
(`together.yaml`). What that settled: `entry: last` is judged by rule 3 with the
last document, so one that comes after a further stage takes its whole stage
out; a due date gets its end of day and its grace before the earliest of several
is chosen; an equal division is made at each step of a route, not once among the
objects at its end.

What it costs: with `entry: last` a document that arrives later changes what was
said of a window already past, which the first document never did. The guide says
so. The check that dates do not go backwards stops nothing under
`backdated: kept`; it says how many do. (Changed the same day, below: it stops.)

## Added on 2026-12-23: presets are files, and each rule says where it came from

What was at issue: where presets live, what a firm may do to the ones that ship,
and what is kept so that two figures of one name counted differently can be told
apart. The format was tried first (`docs/plans/flows/spike/presets/`,
`evidence/presets-trial.txt`); the build is in `evidence/presets-build.txt`.

- **Two sources, one set of names.** Presets ship in the package and a firm adds its
  own in one folder. A firm's file that takes a packaged name is refused, not laid
  over it: `preset: production` has to mean the same in every installation. A firm
  rests its own on it with `extends`.
- **A name never becomes a path.** The folder is listed and names are compared.
  Folders within it are not looked into, and a link is followed only while it stays in
  the folder: refusing every link would have refused each file of a ConfigMap.
- **Read each time.** The files are read at every check, certification and listing, so
  that what the firm just edited is what the next check goes by, and never when a
  figure is read. Nothing is remembered, so nothing goes stale.
- **Sources are kept beside the flow and not in it.** In the definition, a file could
  claim a source nobody gave it; and a version before this one would refuse the kept
  file for a key it does not know, where it now reads past it. They are outside the
  digest, as the preset's name is.
- **The shares of the checks are settings, not rules.** They change what a check says
  and no figure. Raising one weakens what stands between a wrong definition and its
  certification, so the console asks for its name, as it does for the least group.

The three packaged presets are starting points. No trial can show what a sector
needs, and the guide says so.

## Added on 2026-12-23: whoever certifies is told the rules, and `kept` takes no stop away

A security review found that who may write a firm's preset had a say in a
certification that the certifier did not see. `flow check` said the rules and
`flow certify` did not, so a preset changed between the two was certified unread;
and under `backdated: kept` the check of the stages' order stopped nothing, so a
preset could take away a stop somebody would have had to accept by name. Both were
reproduced and the remedy tried first
(`docs/plans/flows/spike/certify-rules/`, `evidence/certify-rules-trial.txt`; the
build is in `evidence/certify-rules-build.txt`).

- **Certifying says the rules before anything is kept**, with their sources and how
  they differ from the certified flow of the name. The presets are read once: what is
  said is what is certified.
- **`order_holds` is graded by the same shares whatever `backdated` says.** This takes
  back what was built the same day: a definition most of whose entries come after a
  further stage needs `--accept order_holds` under `kept` too. The worlds' flows need
  none under any packaged preset.
- **What it passed by is kept beside the flow and told to the audit trail**: the
  preset's name, the rules that are not the default and the shares. It is a record of
  the certification, so it is in no digest, and where it was not kept that is said.

## Consequences

- A flow over a table that keeps only its present state starts empty and
  fills from the first reading. That is said on the screen, not hidden.
- "The picture follows the data" means its figures do, and that what is new
  is shown as new. Its shape changes when a person certifies the change.
- The console's policy gains one `frame-src`, for the configured Superset
  and nothing else. Superset needs embedding switched on and an account that
  may hand out guest tokens; the narrowest such role is to be measured.
- A caller with row rules is refused, as on the dashboards routes, until
  computing per rule set has been measured and decided.
- Leaving a small group's figure out is a rule of display, not a protection.
  Tried on the customer world with a least group of three: five of the seven
  stage counts left out came back from the figures still shown (what entered
  since the beginning less what left), and a stage left out alone is the total
  less the rest (`docs/plans/flows/spike/service/masking.py`). What protects is
  the permission: a flow is shown only to a caller who may read every table
  it reads, with no row rule and no mask.
- Decided with this record, and open to measurement later: a record of
  present-state counts keeps counts only, never which objects; a stage of
  fewer than five objects shows no figure (`flows.min_group`); the flow panel
  reads Superset through Truejoin while the dashboards of ADR 16 keep their
  direct connection; there is no isometric view.
- The development schemas cannot test this. Two worlds with chains, traps and
  figures worked out by hand come first, and worlds set aside before any
  discovery rule exists, as ADR 16 required.
- One replica and an in-process feed mean a restart drops every stream; a
  client reconnects and is sent a snapshot.
- Measures of success, reported together: whether a flow's figures meet the
  hand-worked ones and conserve (what entered less what left is the change in
  stock), how many questions a person was asked, and the delay and frame time
  of the screen against thresholds written before they are measured.
