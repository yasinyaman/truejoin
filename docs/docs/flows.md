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

When masking is on and the flow reads a column that is masked for a caller with
no role, by the database's approved catalog as it is now, both commands say so
in one line: how many such columns, and that such callers will be refused the
flow ([Who may read](#who-may-read)). It stops nothing: for those who may see the
column the flow is as good as any. With masking off, or no approved catalog,
nothing is said.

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

## How an object's way is counted

An object goes through its stages by these rules, and every figure is read from
the way they give:

1. An object counts when its own conditions hold, and a document carries it only
   when every object on the document's route counts.
2. A dated stage is entered once, with the first document that counts. A stage
   read from a log is entered at every row that says so.
3. A date only moves an object forward. A dated entry is dropped when a further
   dated stage was entered **before** it: by the day where one of the two keeps
   only the day, by the moment where both have a time. What is equal drops
   nothing. An entry from a log is never dropped and drops nothing.
4. What is left, in order of time, is the object's way. An entry that keeps only
   the day stands right after the last timed entry of that day that is of an
   earlier stage, or at the start of the day when there is none. Those that land
   in one place follow the order of the stages.
5. An entry into the stage the object already stands in is none: a log that
   writes a row at every save makes one stay, not several.

So an order placed, invoiced and paid on one day was in all three stages, with 0
days between them. A dated stage that follows a timed one on the same day is
entered at that time: 0 days again. The other way round, from a day to a time
later in it, the days are counted from the start of the day (15:00 is 0.63 of a
day), because the date says no more. Whether an entry is late is asked of the
date itself, never of where it stands in its day: due on the third and paid on
the third is in time.

The `order_holds` check counts what rule 3 drops. Documents dated the same day
are in no wrong order and do not stop a flow.

What these rules cost:

- **Exactly midnight is read as a day.** Nothing in a definition says that a
  column keeps only the day; it is read from the value. A log row or a timestamp
  at exactly 00:00:00 is placed in its day by the order of the stages, not by the
  clock: an object lost at midnight sharp and opened again at ten that day ends
  as lost, where `lost` is the later stage. Its order among other days does not
  change. A job that stamps its rows with midnight meets this every time.
- **Midnight is the source's.** A column that carries a time zone is read in the
  time zone of the connection. A midnight written in another zone may be three in
  the morning there, and is then a time.
- **A log row that changed nothing can still move an object back** when a dated
  stage came in between: open, quoted on a date, and a row that says `open`
  again takes it from `quoted` to `open`. Where a log writes such rows, leave
  them out with a condition on the log:
  `counts: [{expr: "old_state IS NULL OR old_state <> new_state"}]`.

Rules 3 to 5 read so since 22 December 2026. Before, an entry was also dropped by
a further stage of the same moment, which for dates is the same day, and every log
row was an entry. A flow certified before stays certified and is read by the new
rules: where stages fall on one day or a log repeats itself, its figures differ
from the ones it gave.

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

A key or user with the `read` permission, and then by what is withheld from
them. The figures are sums over every row, which a row rule or a mask cannot be
put into, so a flow is given whole or refused with 403:

| The caller | Is given |
|---|---|
| has row rules, on any table | no flow |
| has no masked columns (masking is off, or a role lifts it) | every flow |
| has masked columns | the flows that read **none of the columns masked for them** |
| has masked columns, and the database has no masking labels | no flow |

What a flow reads is every column its definition names, in a condition, a link,
a date, a share or a unit as much as in an amount. Which of them are masked is
decided at each request, for the caller's roles as on the table routes, by the
labels the database's approved catalog gives at that moment: approve a catalog
that labels one more column and the next read is judged by it, with no restart
and nothing certified again. A name is matched without regard to case. A table
the catalog labels nothing of, beside others it does, has nothing masked. A
database with no approved catalog, or one that labels no column, is another
matter: what should be masked there is not known, so it is not taken for nothing.

The list leaves out the flows the caller may not have. Asked for by name such a
flow answers 403, so that it exists can be learnt; which column closed it is not
said.

While authentication is off the routes answer in development
only, and what is masked for a caller with no role is masked for everybody. A flow over a table this server does not serve
(`settings.excluded_tables`, `included_tables`) is not certified and not
served. `flows` is a reserved database name.

Each list, look and read leaves one audit event: who, which flow, which
tables and how many figures; never the SQL, a figure or a value. A read refused
because of the caller's row rules or masks leaves one too, with status
403 and the flow and the database asked for, and no column.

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
