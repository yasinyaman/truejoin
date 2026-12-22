---
description: "Truejoin reads where a business's objects stand, stage by stage, from a definition a person certified: the commands that check and certify one, and the routes that serve its figures."
---

# Flows: figures from a certified definition

A **flow** says where the objects of one database stand: the one object it
follows (an order), the documents that move it, and the stages it passes
through, each read from a date, another document's date, a log of changes or
today's state. Once a person certifies the definition, Truejoin serves its
figures: how many stand in each stage, what entered, left and moved in a
window, amounts, the median days of a move and the share that came late. The
design and its reasons are in
[ADR 18](adr/0018-flows-from-a-certified-definition.md).

!!! note "What is not there yet"
    Figures only: there is no screen, a definition is written by hand, and
    certifying is done by command. The figures were held to two worlds worked
    out by hand, on PostgreSQL and MySQL; the SQL for SQL Server and Oracle is
    written and has not run on them. What one read costs a source database has
    not been measured: it is some ten aggregates over whole tables.

## Check and certify

```bash
truejoin flow check   -d erp -f orders.yaml                   # asks the database; changes nothing
truejoin flow certify -d erp -f orders.yaml --by ayse
truejoin flow certify -d erp -f orders.yaml --accept units    # a stop somebody has looked at
truejoin flow list
truejoin flow show orders                                     # as a file
```

```yaml
format: truejoin-flow/0
name: orders
dialect: postgres                       # postgres | mysql | tsql | oracle
follows: order                          # counted once, wherever it stands
objects:
  order: {table: orders, key: id, counts: [{expr: "state <> 'cancelled'", evidence: human}]}
  shipment: {table: shipment, key: id, via: [[shipment_of_order]]}
links:
  shipment_of_order: {from: shipment, to: order, match: {order_id: id}, evidence: schema}
stages:                                 # in the order an order passes through them
  - {id: placed, object: order, kind: milestones, at: ordered_at, evidence: human}
  - {id: shipped, object: shipment, kind: chain, at: shipped_at, evidence: human}
measures:
  amount: {object: order, expr: amount}
```

**Check** asks the database one aggregate question for each thing that may be
wrong (stages in the wrong order, documents no route leads from, mixed units,
dates that are missing) and prints what it found, never a row's value. No
check sees a condition that was never written: an order that should not count
moves from stage to stage like any other, and everything still adds up. Read
the conditions the report lists and ask what is missing from them.

The checks and the figures are asked with the database's read-only account
(`readonly_username`) when it has one, and with the main account otherwise. It
has to see every row a figure is about: what a policy in the database hides from
it is in no figure.

The checks read the database's dates by this server's clock, with no offset:
which time zone a database keeps cannot be said yet.

**Certify** runs the checks again. A `STOP` keeps the flow from being
certified until it is fixed or accepted by name; a check the database did not
answer cannot be accepted and has to be asked again. The certified flow is
kept in `settings.flows.storage_path` (`./data/flows` by default; back it up
with the rest of `/app/data`), with a place for every stage and a fingerprint
of the tables it reads. The file you gave is only read.

A name stands for one certified definition: certifying another under the same
name removes the one before, also when the two were certified on different
databases. If the one before cannot be removed, the command says so and exits 1:
the new one is kept and certified all the same, and the audit event names the
step that failed. A kept file that was changed by hand is a draft, and is
refused until it is certified again. A file that cannot be read is skipped, with
a line in the log, and the other flows are served; so is a file somebody put in
the folder under a name of their own. A definition is not a secret: a kept file
is as readable as the umask of whoever ran the command makes it, and the
server's user has to be able to read it.

## Read the figures

```text
GET {api_prefix}/flows                          the certified flows that fit the database
GET {api_prefix}/flows/{name}                   the definition, its evidence, where stages are drawn
GET {api_prefix}/flows/{name}/metrics?from=&to= the figures of one window
```

`?database=` names the database; with exactly one configured it may be left
out. `from` is in the window and `to` is not, both on the database's own clock
and without an offset; what stands where is read at `to`. A flow that keeps
only today's state gives how many count and stand in each stage now, whatever
the window, and says why it has no more.

```json
{
  "name": "orders", "from": "2026-06-01T00:00:00", "to": "2026-07-01T00:00:00", "least": 5,
  "counted": {"value": 212},
  "stock": {"placed": {"value": 31}, "shipped": {"value": null, "below": 5}},
  "...": "inflow, outflow, transitions with their median days, measures, late"
}
```

Before each read the tables are compared with what they were when the flow
was certified. A column it reads that is of another kind answers 409: the
schema changed, and the flow has to be certified again. A database that lacks a
table or a column the flow reads (or whose account may not see it) answers 409
as well, and is said to be one the flow is not for.

Two reads of figures run at once in a server, and beside them four of the list
or of one flow, which read the database's catalog only; one more of either
waits five seconds for its turn and is then told 429. A database that does not
answer is given up and answers 502 with the kind of the error: thirty seconds
each for connecting, for its catalog, for one figure and for letting go. What a
question that was given up goes on costing the database has not been measured.

### Who may read

A key or user with the `read` permission from whom **nothing** is withheld.
The figures are sums over every row, which a row rule or a mask cannot be put
into, so a caller with row rules (on any table) or with masked columns is
refused with 403. While authentication is off the routes answer in development
only. A flow over a table this server does not serve
(`settings.excluded_tables`, `included_tables`) is not certified and not
served. `flows` is a reserved database name.

Each list, look and read leaves one audit event: who, which flow, which
tables and how many figures; never the SQL, a figure or a value. A read refused
because the caller has row rules or masked columns leaves one too, with status
403 and the flow and the database asked for.

### Small groups

A figure about fewer objects than `settings.flows.min_group` (5) is given as
`{"value": null, "below": 5}`. What a figure is about:

| Figure | Is about |
|---|---|
| counted, stock | the objects counted |
| inflow, outflow, a move | the entries, leavings or moves (one object that came twice is two) |
| median days | the moves behind it |
| an amount | the objects standing in the stage that have a part in it |
| late share | the entries that had a date to be held against |
| undated | the entries or documents without a date |

A figure about none at all is given, as 0.

This is **a rule of display, not a protection**. What is left out can often be
worked out from the figures beside it: what entered a stage since the
beginning less what left it is what stands there. What protects a flow's
figures is who may read them.
