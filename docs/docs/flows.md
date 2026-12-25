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
    A definition is written by hand, and certifying is done by command. The one
    thing the [screen](#on-the-console) can change is where a flow is drawn, for
    an administrator. What load a read puts on a source database has
    not been measured: it is some ten aggregates over whole tables
    ([in one statement or in as many](#how-the-database-is-asked)).

    The figures are held to two made-up worlds worked out by hand, and to no
    firm's own data. What the tests in the repository ask of each engine is not the same:

    | Engine | What is asked of it |
    |---|---|
    | PostgreSQL | one of the two worlds: the figures, the checks, the service. Each of the [settings](#set-how-it-is-counted), by hand |
    | MySQL | the other world: the figures, the checks, the service. The settings only in that two ways of asking agree |
    | Oracle | small cases by hand: what stands in each place, what entered and left, the moves and their days, and a history. No amount, no late share, not the checks and not the service |
    | SQL Server | nothing: its SQL is written, and the tests run it only translated, on DuckDB |

    The first three are asked in CI, on every pull request.

## Check and certify

```bash
truejoin flow check   -d erp -f orders.yaml                   # asks the database; changes nothing
truejoin flow certify -d erp -f orders.yaml --by ayse
truejoin flow certify -d erp -f orders.yaml --accept units    # a stop somebody has looked at
truejoin flow list
truejoin flow show orders                                     # as a file, and its rules above it
truejoin flow presets                                         # the presets a definition can name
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

A `table`, wherever a definition names one, may not have the name of a step in the
statements Truejoin writes. Those names are Truejoin's own and all begin with `tj_`:
`tj_visits`, `tj_entries`, `tj_documents`, `tj_moments` and some others, each also with a number after
it (`tj_documents_2`, a second measure's). The step would be read in
the table's place, so the flow is refused, and the refusal names the table. How the
name is capitalised is no matter. The data has to be in a **table** of another name: a
view will not do, because a flow reads only what the database lists as a table. Any
other name is read, `visits` and `documents` among them.

**Check** asks the database one aggregate question for each thing that may be
wrong (stages in the wrong order, documents no route leads from, a line that
names two records, mixed units, dates that are missing) and prints what it found, never a row's value. No
check sees a condition that was never written: an order that should not count
moves from stage to stage like any other, and everything still adds up. Read
the conditions the report lists and ask what is missing from them.

The checks and the figures are asked with the database's read-only account
(`readonly_username`) when it has one, and with the main account otherwise. It
has to see every row a figure is about: what a policy in the database hides from
it is in no figure.

The checks read the stages as they stand now: by [the clock the definition
says](#a-clock-whose-days-they-are), or by this server's where it says none.

### From which share a check says more

Four checks compare a part with a whole: entries that come after a further stage
(`order_holds`), what is nobody's, what has no date, and entries that fall on another
day by the reader's clock. Two settings say from which part on:

| Setting | Default | From this part on |
|---|---|---|
| `settings.flows.checks.warn_share` | `0.2` | the check says `WARN` instead of `info` |
| `settings.flows.checks.stop_share` | `0.5` | `order_holds` says `STOP`; the others never do |

A part equal to the share has passed it. The two are held as a pair,
`0 < warn_share <= stop_share <= 1`; where they are equal, `order_holds` goes from
`info` to `STOP`. They change what a check says and no figure, so changing them
makes no draft: a flow certified before stays certified, and the next check or
certification goes by the new ones, with no restart. The console asks for their
names to be typed: raised, they let a definition whose stages are in the wrong
order pass. `flow check` and `flow certify` therefore say the shares when they are
not the default, and a certification keeps the ones it went by. Each is a number:
`true` and `false` are refused, in the file and from the console.

### Masked columns

When masking is on and the flow reads a column that is masked for a caller with
no role, by the database's approved catalog as it is now, both commands say so
in one line: how many such columns, and that such callers will be refused the
flow ([Who may read](#who-may-read)). It stops nothing: for those who may see the
column the flow is as good as any. With masking off, or no approved catalog,
nothing is said.

**Certify** first says what is about to be certified, before anything is kept: the
six rules the flow is counted by with [where each came from](#where-a-rule-came-from),
the [places](#places-stages-gathered-together) its stages are gathered into when it
says any, its [goal](#a-goal-the-stage-it-is-there-to-reach) when it says one, and what of the three
is not as in the certified flow of the same name. A
[preset](#presets) may have changed since `flow check`; the presets are read once
here, so the rules printed are the ones certified.

It then runs the checks again. A `STOP` keeps the flow from being
certified until it is fixed or accepted by name; a check the database did not
answer cannot be accepted and has to be asked again. The certified flow is
kept in `settings.flows.storage_path` (`./data/flows` by default; back it up
with the rest of `/app/data`), with [where every stage and place is drawn](#where-it-is-drawn)
and a fingerprint of the tables it reads. The file you gave is only read.

What the certification passed by is kept beside the flow (`passed_by` in the kept
file: the preset's name, the rules that are not the default and the two shares),
outside the definition and its digest, and `flow show` prints it with the checks
that were accepted by name. The audit event has the same, for what is not the
default:

```text
flow certify e82ceea4e5d5, preset acme, rules entry=last backdated=kept grace_days=45, shares warn=1 stop=1, accepted order_holds
```

For a flow certified before this was kept, `flow show` says that its shares were
`not kept`.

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

An object goes through its stages by these rules, unless its definition [sets
one of them otherwise](#set-how-it-is-counted), and every figure is read from the
way they give:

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
- **Midnight is the source's**, unless the definition says
  [a clock](#a-clock-whose-days-they-are). A column that carries a time zone is then read in the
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

## Set how it is counted

The rules above make some choices that firms make differently: a manufacturer's
delivery is over with the last shipment, a retailer's with the first. A
definition may set six of them:

```yaml
name: orders
rules:
  entry: last
  grace_days: 2
```

| Setting | Values (the first is what a flow that says nothing gets) |
|---|---|
| `entry` | `first`, `last`: the document a dated stage is entered with |
| `backdated` | `dropped`, `kept`: a dated entry after a further dated stage (rule 3) |
| `days` | `elapsed`, `calendar`: how the days of a move are counted |
| `due_day` | `start`, `end`: what a due date that keeps only the day means |
| `grace_days` | `0` to `365`: the days after a due date that are still in time |
| `shared` | `by_line`, `equal`: how a document that leads to several records is divided |

The sets are closed: any other setting or value is refused when the file is
read, with those there are.

**`entry: last`.** An order ordered on 1 June is shipped on the 5th and again on
the 12th. With `first` it was shipped on the 5th, 4 days after it was ordered;
with `last` on the 12th, 11 days after. Three things follow:

- Rule 3 judges the document that was chosen. Paid on the 8th, the order was
  shipped **after** a further stage: `backdated: dropped` leaves `shipped` out
  altogether (ordered, paid), and the first shipment does not stand in for it.
  With `kept` its way is ordered, paid, shipped, and it stands in `shipped`.
- A later document changes what was said of earlier windows. An order shipped in
  June is in June's figures until a second shipment is dated in July: read again
  after that, June no longer has it as shipped.
- A stage read from a log is entered at every row that says so, and a date in
  the followed object's own row is one value: there the setting changes nothing.

**`backdated: kept`.** An order received on 29 May was approved, by the date
typed in, on 5 June. `dropped` leaves the approval out: received, stored. `kept`
counts it where its date puts it: received, approved, stored. The check
`order_holds` grades such entries by [the same shares](#from-which-share-a-check-says-more)
as dropped ones, and says that they are counted: by default a few are information,
from a fifth of a stage's entries on it warns, and from half on the flow is certified
only with `--accept order_holds`. That many mean, more often than not, that the stages are in
the wrong order, and `kept` may come from a preset somebody else wrote.

**`days: calendar`.** Entered at 23:00 and left at 01:00 is 0.08 days by the
clock and 1 by the calendar; 09:00 to 17:00 of one day is 0.33 and 0. It is the
day of leaving less the day of entering, on the clock the definition says or else the
database's own.

**`due_day: end`.** Due on 3 June, with no hour, and paid on 3 June at 15:00:
late with `start`, because the date reads as midnight, and in time with `end`.
A due date with a time in it is left as it is, and so is a payment that keeps
only the day: due and paid on the 3rd is in time either way.

**`grace_days: 2`.** Due on 3 June and paid on the 5th at 10:00: late by the
start of the 3rd plus two days (the 5th, 00:00), and in time with `due_day: end`
as well (the end of the 5th). Both are applied to each due date before the
earliest of several is taken. A due date in the year 9999, which some write for
"none", gets no days.

**`shared: equal`.** An invoice of 3,000 bills one order by a line of 1,000 and
another by a line of 2,000. `by_line` gives them 1,000 and 2,000, `equal` 1,500
each. The records a document leads to are counted, not its lines: two lines to
one order are one part. What leads to a record that does not count stays
nobody's, and lines that name no record are together one part, nobody's too.
Where a line names a record by several columns, it names one only with all of
them: a line with one of them empty names none, whatever the others say.
Along a route each step divides again: a payment of two invoices, one of them
for two orders, gives those a quarter each.

Where the link is a `match`, with no table of lines, it matters which way it is
walked:

- **From the record that is named to the rows that name it** (a production, and
  the moves that went into it): divided evenly among those rows, as if the link
  had no `share`.
- **From the record that names to those it names** (a payment that carries a
  reference, and the orders of that reference): divided evenly among the orders
  that carry it. A payment of 900 whose reference three orders carry gives each
  300, and the 300 of one that does not count is nobody's. A reference no order
  carries leads nowhere, and its payment is nobody's whole.

`by_line` has no lines to divide by in the second case and divides nothing: each
of the three orders is given the 900, and the amounts add up to more than the
payments. The `link_fans` check warns of it.

!!! warning "Name a record by what tells it apart"
    Where a payment leads to orders through a table of lines, the columns that
    name the order have to be ones no two orders that count share. Where two of
    them carry the number a line names, each is given the line's whole part,
    under `by_line` and `equal` alike.

    The `lines_name_one` check **stops** such a flow, and says the link, the
    object and how many records one line names. It is asked of the records a
    route **arrives at** by a `through`, the `to` end or the `from` end,
    whichever way the route walks the link, where the lines name them by other
    than their `key`. Only records that count are counted: an order cancelled and
    issued again under its number passes, and so does a number two orders share
    and no line names. The end a route leaves from is not asked: where lines name
    the payment by a number two payments share, each leads on with its own
    amount, and nothing is given twice.

    Name the records by their key, or by further columns that tell them apart;
    or accept what it found by name, `--accept lines_name_one`, which is kept
    with the certification.

A flow read from today's states has no moments, and no setting changes it.

### Presets

`preset: production` starts from a named set of rules; what `rules` says is
written over it. Three ship with the package:

| Preset | Says |
|---|---|
| `production` | `entry: last`, `backdated: kept`, `grace_days: 2` |
| `retail` | `due_day: end`, `days: calendar` |
| `services` | `shared: equal`, `grace_days: 5` |

!!! warning "Starting points"
    These three are guesses at where a firm of that kind might begin. Nothing
    was measured that says a manufacturer allows two days or a consultancy five.
    Check each value against how your firm counts.

### A firm's own presets

A firm keeps its own as files in `settings.flows.presets_path`
(`./data/flow-presets` by default; no folder means none), one preset in each:

```yaml
# data/flow-presets/acme.yaml
preset: acme                # the file's name
title: Acme                 # may be left out
extends: production         # one other preset to rest on; may be left out
rules:
  grace_days: 3
```

A definition with `preset: acme` and `rules: {entry: first}` is then counted by:

| Rule | Value | Came from |
|---|---|---|
| `entry` | `first` | `definition` |
| `backdated` | `kept` | `preset production` |
| `days` | `elapsed` | `default` |
| `due_day` | `start` | `default` |
| `grace_days` | `3` | `preset acme` |
| `shared` | `by_line` | `default` |

The order is: the defaults, the lowest preset of the `extends` chain and each on
top of it, the preset that was named, the definition. A rule came from the
**last** of them that says it, also when it repeats what the one before said.

`truejoin flow presets` lists the presets that can be used, each with what it
rests on and the rules it ends with, and the files that give none, each with why.
It exits 0 also when there are such files. Refused is:

- a file that cannot be read, or says a key other than those four, or a rule or a
  value there is none of;
- a file whose `preset` is not its own name. A name is lower-case letters, digits,
  `-` and `_`, starting with a letter, at most 64. `Acme.yaml` is therefore none, and
  never stands in for `acme`;
- a name the package has: a name means one thing. Rest on the packaged preset with
  `extends` instead;
- `extends` to a preset that is not there or cannot be used, and presets that rest on
  one another in a ring;
- a file larger than 64 kB (the largest that ships is under 500 bytes); the rest of it
  is not read;
- a file that uses an alias (`*name`) or a merge key (`<<`), with which a few hundred
  bytes can ask for hours of work, or that writes a key twice, of which YAML would
  silently take the last. A flow's definition that writes a key twice is refused as
  well; aliases and merge keys it may use;
- a link that does not end in the folder. Whether it leads outside, to nothing or round
  to itself, the same is said of it, so that it does not tell what is outside. One that
  ends in the folder is followed, which is how Kubernetes mounts a ConfigMap. That a
  file swapped for a link while it is being read is not followed either takes calls that
  Linux and macOS have; on a system without them (Windows) the rest holds.

One such file takes no other down, except the presets that rest on it; a definition
that names it is refused with the same reason, unless it says all six rules itself
(below). Only files that end in `.yaml` directly in the folder are looked at,
not those in folders within it.

While the **package's** own folder cannot be read or holds no preset (a broken installation), no preset can
be used, the firm's included: which names are the package's is then not known.
`flow presets` says so, and `flow check` and `flow certify` do of a definition that
names one. The firm's folder unread takes only the firm's presets away.

The files are read at each check and each certification, so an edited preset is
what the next `flow check` or `flow certify` goes by, and never to read a figure.
Whoever may write to the folder therefore has a say in how the next flow is counted:
read the rules `flow certify` prints. Certifying writes the
**resulting** rules, all six, into the kept flow, with the preset's name and where
each rule came from beside them. A preset that is changed, broken or removed later
changes no certified flow and nothing `flow show` says of it; `flow check` of the
definition then says which rules are no longer the certified ones, or why the
preset cannot be used.

### Where a rule came from

`flow check` and `flow certify` print the six rules of the draft with their sources, `flow show`
those of the certified flow, as comments above its file, and `GET /flows/{name}`
gives them as `counted_by`:

```json
{"preset": "acme", "rules": {"entry": {"value": "first", "from": "definition"}, "...": {}}}
```

For a flow certified before sources were kept they are not guessed: `flow show`
says `not kept` and the route gives `null`, unless the flow says no rule at all,
which makes each the default. Certify it again to have them. The file `flow show`
prints says every rule itself, so a flow certified from it has `definition` as the
source of each, and the digest it had. Nothing is then taken from the preset it names:
when that is gone or cannot be used, `flow check` and `flow certify` say so and go on. A
definition that leaves even one rule to such a preset is refused.

### What it changes in a certification

The rules that are not the default are part of the definition a certification is
of: change one and the flow is a draft. A rule that says the default is the same
as none, so a flow without rules has the digest it always had, and what was
certified before there were rules still is. The preset's name and the sources are
not part of it: a kept file in which somebody changed only those is still certified.

`GET /flows/{name}` gives all six rules in its `definition` too, those at their
default included.

### What is not offered

- **A shared document counted whole for each** (`shared: undivided`): the amounts
  then add up to more than the documents. In the world this was tried on, 4,500
  billed read as 7,500.
- **Counting an entry into the stage an object already stands in** (`re_entry`):
  it brings back what rule 5 is for, one wait counted as several.
- **Working days** (`days: business`): they need the firm's own calendar.

## Places: stages gathered together

Ten stages are what a definition needs and more than a person wants to look at. A
stage may say the **place** it is in, and the figures can then be read by place:

```yaml
stages:
  - {id: requested, object: order, kind: milestones, at: ordered_at, place: vendor}
  - {id: approved, object: order, kind: milestones, at: approved_at, place: vendor}
  - {id: received, object: receipt, kind: chain, at: received_at, place: warehouse}
  - {id: stored, object: move, kind: chain, at: stored_at, place: warehouse}
  - {id: delivered, object: delivery, kind: chain, at: sent_at}
```

The places here are `vendor`, `warehouse` and `delivered`: a stage that says none is a
place of its own, called by its id. They are in the order of their first stages. A
place is named as a stage is (lower-case letters, digits and `_`), and not as any
stage of the flow is.

There is one rule. An object's entries into stages, as the [rules above](#how-an-objects-way-is-counted)
leave them, are turned into entries into places, and **of entries that follow one
another in one place only the first is kept**. An order requested on 1 March,
approved on the 3rd, received on the 9th and stored on the 10th:

| By stage | By place |
|---|---|
| `requested` 1 March, `approved` 3 March, `received` 9 March, `stored` 10 March | `vendor` 1 March, `warehouse` 9 March |
| three moves: 2, 6 and 1 days | one move, `vendor` to `warehouse`: 8 days |

So:

- What stands in a place, and its amount, is what stands in its stages together. What
  entered and left it is that of its stages less the moves between them.
- An object that skips a place's first stage is in the place all the same, from the
  stage it did enter.
- One that leaves a place and comes back has entered it twice, as a lost lead that is
  opened again has.
- The stages of a place need not stand next to each other. Entries of the same moment
  keep the order of the stages.
- The days of a move run from entering the one place to entering the next. They are not
  the days of the stages added up: a median is not.
- In a flow of today's states a place holds what stands in any of its stages now; an
  object that two of their conditions hold for is there once.

```text
GET {api_prefix}/flows/{name}/metrics?from=&to=&by=place
```

gives the same answer with places where the stages were. `by` is `stage` when it is
left out, the answer says which it is, and any other word is refused with 422. A flow
that says no place answers with each stage as its own.

**How late an entry is stays a stage's**: `late` is by stage in both answers, since a
due date is held against one stage and not against a place.

A [small group](#small-groups) is judged by the place's own number: with the least at
five, two stages of three orders each are held back and the place of six is given. Who
may read is the same for both, and the place view reads nothing the
other does not.

A place is part of the definition a certification is of: name one, or move a stage to
another, and the flow has to be certified again. A definition that names none has the
digest it always had, and stays certified. The checks are of stages. `flow check` and
`flow certify` print the places, and that they are not those of the certified flow of
the name where so; `flow show` prints them above the file. The steps that read a flow by
place (`tj_stage_entries`, `tj_in_place`, `tj_place_turns`) are among the names no table of a
flow may have.

The figures by place are held to a case worked out by hand, on PostgreSQL, MySQL and
Oracle, and to the two worlds, whose stages they have to add up from, one on PostgreSQL and
one on MySQL.

## A goal: the stage it is there to reach

A definition may name one of its stages as the goal, at its top level:

```yaml
goal: delivered
```

Two figures come of it, in the answer [by stage](#read-the-figures):

```json
"goal": {"stage": "delivered", "reached": {"value": 4}, "waiting": {"amount": {"value": 3500}}}
```

- **`reached`** is what entered the goal's stage in the window: that stage's `inflow` and no
  other count. An object that enters it twice counts twice.
- **`waiting`** is, for each measure, the amount that stands at `to` in the stages **written
  before the goal**, as one figure.

"Before" is the order the stages are written in, and nothing else. So a stage an object goes
to after the goal or instead of it, a return, a loss, a cancellation, is written after it:
written before, what stands there would be waiting. No check sees that.

`waiting` is held back or given by the number of objects behind it as a whole, whatever its
stages' own amounts are. With the least at five, 3,500 of six orders is given though each
stage has fewer than five. As everywhere, this is a rule of display and [not a
protection](#small-groups): the difference between it and the amounts that are given is what
those held back add up to.

The place view has no `goal`: the goal's place may hold other stages too, before it or after
it, and what enters the place is then not what reached the goal. Ask by stage for it.

A goal is part of the definition: name one, or another, and the flow has to be certified
again. A definition that names none has the digest it always had, and its answers are what
they were. A goal that is no stage of the flow is refused when the definition is read, and
so is any goal of a flow of today's states: nothing is known to enter a stage there. `flow
check`, `flow certify` and `flow show` say the goal in one line, and the first two that it is
not that of the certified flow of the name where so.

## A clock: whose days they are

A database often keeps UTC while the business goes by its own clock. What was done in Istanbul at
half past one on 1 June is then written as 22:30 on 31 May, and is counted in May. A definition may
say both clocks, at its top level:

```yaml
clock:
  day: Europe/Istanbul   # whose midnight a day begins at
  columns: UTC           # what the columns with no time zone were written by
```

Every moment is then read on the business's clock, as it is read: windows and months, the day two
documents share, what keeps only the day, `days: calendar`, and lateness. `from` and `to` are given
on that clock too.

| Column (PostgreSQL) | Is read as |
|---|---|
| `timestamp` | written by `columns`, turned to `day` |
| `timestamptz` | the moment it says, turned to `day`; `columns` has no say in it |
| `date` | that day. A day is nobody's to turn |

- Both are said, by their names in the time zone database (`Europe/Istanbul`, `UTC`). An offset
  (`UTC+3`) is refused. Where clocks change in spring and autumn, each moment is turned by the
  offset of its own date.
- **Only a flow written for PostgreSQL can say a clock yet.** The others are refused: they name zones
  and turn moments otherwise, and none of it was tried there. So is a flow of today's states, which
  reads no date, and one that reads a moment from a column of text.
- **It is part of the definition.** Saying one makes the flow a draft again and changes its figures
  mostly by what was done in the evening and at night. `check` and `certify` say it, and say when it
  is not that of the certified flow of the name. A definition that says none is read as it always was.
- **A day written without its hour into a column that has one is a trap.** In a `timestamp` column kept
  in UTC, `2026-05-07 00:00` may stand for the day, 7 May, or for three in the morning in Istanbul.
  It is read as three in the morning: nothing in the data tells the two apart.
- Elapsed days are by that clock as well: from noon to noon over the night clocks go forward is a
  whole day, though 23 hours went by. In the hour that comes twice in autumn, a column with no time
  zone kept on such a clock (`columns: Europe/Berlin`) does not say which of the two it means.

One read of 50,000 made-up records took 0.99 to 1.12 times what it took without a clock.

## Where it is drawn

A definition may say where its stages and places are drawn, under `layout`:

```yaml
layout:
  positions:                            # of stages
    requested: [0, 0]
    approved: [240, 0]
  place_positions:                      # of places
    vendor: [0, 0]
    warehouse: [240, 0]
  icons:                                # of stages and places, one list for both
    vendor: delivery-truck
    warehouse: inventory-management
    approved: checkmark--outline
```

None of it has to be written. Certifying works out a position for every stage, from the
definition's order and the moves the data has made, and in the same way for every place,
from the moves between places (going between the stages of one is none). A flow that says
no place has none for places. A position is the corner of a cell 240 wide and 120 high,
and each is two finite numbers from -100,000 to 100,000, as one [saved by
hand](#saving-where-it-is-drawn) is: `flow check` and `flow certify` refuse any other
(`.nan`, `.inf`, `1.0e+13`), and name it.

Two stages, or two places, that a definition draws over each other are told by both
commands, in a line that starts `where it is drawn`, and not refused: the figures are right
all the same, and it can be put right on the screen as well as in the file. So is one it
draws over where another stands in the certified flow of the name.

A flow certified before positions were held to that reach is served as it was. A position of
it that cannot be used is left out, and the server's log names the file once: the stage or
place is given a free position as if it had none, here and at the next certification.

**What has a position is not moved.** The one the file brings stands; where it brings
none, the one the certified flow of the same name had; and only what has neither is
given a free one among the others. A position of a stage or a place the flow does not
have is left out of what is kept.

This is **display and not the definition**, the [pictograms](#pictograms) too: it is in no digest and changes no figure, and
a flow whose layout changed stays certified.

`GET {api_prefix}/flows/{name}` gives `positions`, and `place_positions` for a flow that
says places, and `icons` for one that gives any; `flow show` prints them in the file, under `layout`. For a flow certified
before places had positions they are worked out from the order of the places alone, until
it is certified again.

### Saving where it is drawn

What a flow looks like can be changed without certifying it again:

```text
PUT    {api_prefix}/flows/{name}/layout   {"positions": {"approved": [240, 120]}, "place_positions": {"vendor": [0, 240]}}
DELETE {api_prefix}/flows/{name}/layout   as it was certified
```

Either part may be left out. What is not said stays where it is, and what was saved before
stays saved. Both answer 200 with what `GET {api_prefix}/flows/{name}` gives, and it is
drawn so for everybody.

**It takes nothing from the certification.** The certified file is not written again: its
digest, who certified it and every figure are what they were. The positions are kept in a file
beside it, in `settings.flows.storage_path` (`<the flow's file>.layout.json`): **back the two up
together**. Without that file the flow is drawn as it was certified, and so it is when the file cannot be read;
of one that holds something unusable the rest is used, and the server's log names the file once.

**A new certification keeps the positions by name**, as it keeps those of the certified file:
a stage or a place that is still in the flow stands where it was put, unless the definition
brings a position of its own. They are in the certified file from then on, so `DELETE` goes back
to them and not to what was before. A position saved in the moment another definition is being
certified under the name can be lost.

**Who:** the `admin` permission, and beside it all that [reading the flow](#who-may-read) takes:
`read`, no row rules, and no column the flow reads masked for the caller.

| Refused with | When |
|---|---|
| 400 | the caller went away before the body's end; the audit event alone tells it |
| 401, 403 | no key; no `admin` or no `read`; row rules; a masked column the flow reads |
| 404 | no such flow, or no such database |
| 409 | the flow's file was changed by hand; the database is not, or no longer, one it fits; it was certified anew in that moment |
| 422 | nothing is said; a name that is no stage (or no place) of the flow; a place's position on a flow that says no place; not two finite numbers from -100,000 to 100,000; a stage that is said would lie over another, or a place over another, each taking its cell of 240 by 120; any other key; a body over 64 kB; a database name of over 63 characters |
| 429, 502 | as a look: the server is busy, or the database did not answer |
| 500 | the folder cannot be written |

Of two saved at the same moment one comes first, and the other is judged by where that one
put things. Only what is said is judged: two that already lay over each other are let be, and two that
change cells are said together. `flow show` prints where things are drawn now.

### Pictograms

`icons` gives a stage, by its id, or a place, by its name, a pictogram. Nothing is
guessed: what is given none has none. These are the names there are, of icons of
[Carbon](https://carbondesignsystem.com/elements/icons/library/)'s:

`anchor`, `box`, `building`, `calendar`,
`chart--line`, `checkmark--outline`, `close--outline`, `customer`,
`delivery-truck`, `document`, `email`, `enterprise`,
`group`, `headset`, `industry`, `inventory-management`,
`location`, `money`, `package`, `phone`,
`plane`, `receipt`, `return`, `shopping--cart`,
`store`, `task`, `time`, `tools`,
`user`, `van`, `wallet`, `warning--alt`.

A name that is not among them is refused when the definition is read, and so is a
pictogram for what is neither a stage nor a place of the flow. As with a position, one
the file leaves out is taken from the certified flow of the same name when that has it:
to change it, write another; leaving it out does not take it off.

## On the console

**Flows** in the console's menu draws the certified flows, for whoever [may read](#who-may-read)
them. A flow's address is its name (`/ui#flows/orders`), and a place or a stage of it can be
in it too (`/ui#flows/orders/warehouse`). Where two databases have a flow of one name, the
database stands before it (`/ui#flows/erp:orders`).

![A supply flow by its places on the Flows screen: four figures above, the places with what stands in each and the ribbons between them, a table of places by the last eight weeks, and the picked place with its stages](assets/flow-screen.png)

The picture is of a made-up world of eleven orders, from the source tree.

- **The figures above** are how many are in the flow, how many entered its first place in the
  window, the share that came late where the definition has a due date, and the first measure's
  amount over every place. Where it says a [goal](#a-goal-the-stage-it-is-there-to-reach), the
  second is what reached the goal and the last is what waits before it, the same by places and
  by stages. The small lines are the eight weeks of the table below, or its days or months; a
  late share and an amount have no history, and so no line.
- **The drawing** is by place where the definition says places, with a switch to the stages.
  A box has what stands there at the end of the window and at the end of each of those eight; where
  something leaves, a dashed line is the mean of those eight, unless one of them is held back. A ribbon is as thick as the
  objects that moved in the window, with their number and the median days beside it, and each
  object is a dot. Where that would be more dots than can be told apart, or more than 1,000 in
  all, a dot stands for several, and the line under the drawing says how many. A dot's speed
  follows the median days; its place on the ribbon is nobody's.
- **The window** is two dates in the screen's head, both of them in it: the last thirty days
  when the screen opens, up to the end of today by the reader's browser. Others can be set, up to
  today, and **Last 30 days** goes back. What stands where is read at the window's end.
- **The table** under the drawing has what stood where at the end of each of eight **Days**,
  **Weeks** or **Months** that follow one another up to the window's end. A week is any seven
  days; a month is [the route's](#what-stood-before), so the eight are whole calendar months, and
  called by their names, when the window ends with the last day of a month. Pressing one shows it
  everywhere, and they can be played one after another. The window and the unit stay while other
  flows are opened; they are not in the address.
- **A picked place** shows what stands there, what entered and left, its amounts, and the
  stages in it with their own figures.
- **A figure held back** (see [small groups](#small-groups)) is `< n`. Its ribbon is the
  thinnest, whatever the number is, and carries no dots and no days. An amount over every place
  says how many places are held back, beside the sum of the others; where those have none, a dash
  stands in the sum's place, and no 0.
- **Certified anew while it is open**, a flow is opened again by the first read that answers with
  another `digest` than the one on the screen, which then says so. The window, the unit, the view
  and the picked place stay, where the flow still has them; a picked bucket does not. Figures of
  two definitions are never shown together. Where the two go on disagreeing it stops after three
  times and says that. Boxes that are being moved are waited for.
- A flow of today's states is drawn with what stands where, and has no dates to set and no table.
- **Arrange**, for a caller with `admin`, lets the boxes of the view shown be moved: dragged, or
  with the arrow keys, a cell at a time. A box does not go where another stands, and goes no
  further than one column or row past the others. **Save positions** sends those that moved to
  the [route that keeps them](#saving-where-it-is-drawn), for everybody; **Cancel** sends
  nothing; **As certified** asks, and takes back every saved position, of stages and of places.
  Until one of the three the dots stand still, and the list, the dates, the table and the
  switch between the views are out of use. A refused save says why and leaves the boxes where they were put.
  Columns and rows left empty before the first box are not drawn.

Everything on it is what the routes below answer, but the mean of the eight, and an
amount over every place, which the screen adds up where there is no goal. The first figures are one read, and the
eight another that follows; one of them picked is one more, and so is another window or another
unit; and a place with several stages
one more for its window. By place, a flow with a goal is read by stage as well each time, for
the goal's figures and their eight. Each is a read in the audit trail like any other, and none is
asked twice while the flow stays open.

Which day is today is the browser's to say; where a day begins is said by
[the flow's clock](#a-clock-whose-days-they-are). Where it says none it is the database's: in one
that keeps UTC for a business in Istanbul, a day on this screen, and a month, begins at three in
the morning there.

## Read the figures

```text
GET {api_prefix}/flows                          the certified flows that fit the database
GET {api_prefix}/flows/{name}                   the definition, its evidence, its places, its rules and their sources
GET {api_prefix}/flows/{name}/metrics?from=&to= the figures of one window; with &by=place, by place
GET {api_prefix}/flows/{name}/history?to=&unit=&every=&count=&by=place what stood at several moments
```

Beside these, [where a flow is drawn](#saving-where-it-is-drawn) can be saved, with `admin`.

`?database=` names the database; with exactly one configured it may be left
out. `from` is in the window and `to` is not, both without an offset, on the clock
[the definition says](#a-clock-whose-days-they-are) or else the database's own; what stands where is read at `to`. A flow that keeps
only today's state gives how many count and stand in each stage now, whatever
the window, and says why it has no more.

```json
{
  "database": "erp", "name": "orders", "digest": "3f9a…", "from": "2026-06-01T00:00:00", "to": "2026-07-01T00:00:00", "by": "stage", "least": 5,
  "counted": {"value": 212},
  "stock": {"placed": {"value": 31}, "shipped": {"value": null, "below": 5}},
  "...": "inflow, outflow, transitions with their median days, measures, late; and goal where one is said"
}
```

`transitions` lists the moves in the definition's order: by the stage a move
leaves, then by the one it comes to; by place, in the order of the places.

Before each read the tables are compared with what they were when the flow
was certified. A column it reads that is of another kind answers 409: the
schema changed, and the flow has to be certified again. A database that lacks a
table or a column the flow reads (or whose account may not see it) answers 409
as well, and is said to be one the flow is not for.

Two reads of figures run at once in a server, and beside them four of the list
or of one flow, which read the database's catalog only; one more of either
waits five seconds for its turn and is then told 429. A database that does not
answer is given up and answers 502 with the kind of the error: thirty seconds
each for connecting, for its catalog, for one statement of figures and for letting go.
What a question that was given up goes on costing the database has not been measured.

### What stood before

```text
GET {api_prefix}/flows/{name}/history?to=2026-07-01T00:00:00&unit=days&every=7&count=8&by=stage
```

How many counted, and stood in each stage, at the end of each of the last eight weeks,
and how many entered each stage in each of those weeks.

| Parameter | Is | Left out |
|---|---|---|
| `to` | the last moment, without an offset, on the clock the definition says or else the database's own | now; where the definition says no clock, **by the server's**: say it where the database keeps another |
| `unit` | what `every` counts: `days`, or `months` | `days` |
| `every` | how many of them lie between two moments: 1 to 92 days, or 1 to 3 months | 7 days, or 1 month |
| `count` | how many moments, 1 to 53 | 8 |
| `by` | `stage`, or `place` | `stage` |

Anything else answers 422.

**A month** is a calendar month counted back from `to`: the same day of the month at the same
hour, or the month's last day where it has none (from 31 March one month back is 28 February, and
two are 31 January). So `to` decides what the windows are: with the first of a month at midnight
they are whole calendar months. The month is the clock's that the definition says. Where it says
none and the database keeps another clock than the business does, a month begins where that clock says: a business in Istanbul
whose database keeps UTC has its months begin at 21:00 on the day before, and a month back from
30 June 21:00 is 30 May 21:00, not 31 May 21:00. Ask `/metrics` for such a month by its own `from`
and `to`.

```json
{
  "database": "erp", "name": "orders", "digest": "3f9a…", "by": "stage", "every": 7, "least": 5,
  "moments": [
    {
      "from": "2026-05-06T00:00:00", "to": "2026-05-13T00:00:00",
      "counted": {"value": 164},
      "stock": {"placed": {"value": 28}, "shipped": {"value": null, "below": 5}},
      "inflow": {"placed": {"value": 12}, "shipped": {"value": 9}}
    },
    "... seven more, the last up to 1 July"
  ]
}
```

`every` is in the unit that was asked for, which the answer does not repeat. `moments` has
the oldest first. Each is what `/metrics` gives of the window from its `from`
to its `to`, in the same shapes: `counted` and `stock` at `to`, `inflow` in the window. The
stages (or places) are in the definition's order, and a figure about too few is held back
at each moment by itself.

**What has no history:** what left a stage, the moves between stages and their days, the
amounts (so what waits before a [goal](#a-goal-the-stage-it-is-there-to-reach) too; what
reached it is the `inflow` of its stage), and what was late. Ask `/metrics` for the window meant. A flow that keeps only
today's state has none at all, and answers 409 with the reason.

A history is worked out from the dates and logs as they are now. It is not what
`/metrics` answered at the time: a record corrected or cancelled since is read as it is
today.

### How the database is asked

| The database | A read is |
|---|---|
| PostgreSQL | **one statement**, which gives every figure |
| MySQL, SQL Server, Oracle | a statement for each figure, one after another: seven for a flow with one measure of its own object, and more with each further measure and each stage that has a due date |

The figures are the same. They are read in steps they have in common, and PostgreSQL
works a step out once however many figures of a statement read it. Asked for one by one,
each figure works them out again. The other engines treat such steps in ways of their own
and have not been measured, so they are asked as before. There is no setting for it.

When the one statement fails or is not done in thirty seconds, the figures are asked for
one by one, once, and the answer is what those give, an error too. Such a read takes
longer, by as much as the one statement was waited for.

A wait is not repeated at every read. When the thirty seconds ran out, or the statement failed
after a second or longer (a server that ends it by a limit of its own), reads of the same flow,
by the same view and of the same database, are asked for one by one at once for ten minutes,
and the next one tries the one statement again. A failure that came sooner, as when
the connection is lost at once, is not remembered: the next read tries the one statement again. What is remembered
is lost when a setting changes or the server starts again.

The server's log says each time that the one statement was tried and failed, with the
database's name and the kind of the error, and holds no SQL and no value.
The answer and the audit event say nothing of the way a read went, and it is one read of
the two that may run at once.

A **history** is one statement on every engine, whatever the number of moments. There is
no other way to ask for it, so one that fails or is not done in thirty seconds answers
502. It takes one of the same two places. Only PostgreSQL was timed, on a made-up case and
for eight weeks: some two seconds at 50,000 records and eight to nine at 200,000. What it takes goes by how many moments
there are and not by how far apart: eight days and eight months took no longer than eight weeks,
and 53 days 3.3 times as long, 7.3 seconds at 50,000 records. On MySQL, SQL Server and Oracle it
has not been measured.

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

Each list, look, read and history leaves one audit event: who, which flow, which
tables and how many figures; never the SQL, a figure or a value. A read refused
because of the caller's row rules or masks leaves one too, with status
403 and the flow and the database asked for, and no column.
[Saving where a flow is drawn](#saving-where-it-is-drawn), or taking that back, leaves one
event with the action `update`, which says how many positions and never which or where
(`flow layout e82ceea4e5d5: 3 positions`, `flow layout e82ceea4e5d5: as certified`); one that was
refused leaves one with its status, unless the caller has no key or lacks a permission, which
no route of flows records.

### Small groups

A figure about fewer objects than `settings.flows.min_group` (5) is given as
`{"value": null, "below": 5}`. What a figure is about:

| Figure | Is about |
|---|---|
| counted, stock | the objects counted |
| inflow, outflow, a move | the entries, leavings or moves (one object that came twice is two) |
| median days | the moves behind it |
| an amount | the objects standing in the stage that have a part in it |
| `goal.reached` | the entries into the goal's stage |
| `goal.waiting` | the objects standing in all the stages before the goal that have a part in it, together |
| late share | the entries that had a date to be held against |
| undated | the entries or documents without a date |

A figure about none at all is given, as 0.

This is **a rule of display, not a protection**. What is left out can often be
worked out from the figures beside it: what entered a stage since the
beginning less what left it is what stands there. What protects a flow's
figures is who may read them.
