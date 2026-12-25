# Dashboards in Superset

Truejoin can publish a dashboard to Apache Superset from a **profile**: a short
file that says how the tables of one database make up the thing to report on
(which table holds the rows, what it joins to, which rows count, what the
amount, the date and the breakdowns are). The dashboard's shape comes from a
**pattern** that ships with Truejoin; the profile supplies the tables. The
design and its reasons are in [ADR 16](adr/0016-discovered-profiles-and-dashboards.md).

!!! warning "Who reads the data"
    A published dashboard is read by **Superset's own database account**, not
    by Truejoin. Truejoin's row rules, masks and audit do not apply to what
    Superset shows. Give that account read access to the tables a profile
    names and nothing else; `truejoin dashboard publish --dry-run` lists the
    `GRANT` statements.

!!! note "What is not there yet"
    One pattern ships (`transactions`). Tested against Superset 6.1 with
    PostgreSQL and MySQL/MariaDB sources; SQL Server and Oracle profiles
    compile but have not been published in a test. Recognising a database
    seen before was measured on copies of one schema, not yet on two real
    installations of one product.

## Configure

```yaml
superset:
  url: https://superset.example.com
  username: "${SUPERSET_USER}"       # a Superset account that may import assets
  password: "${SUPERSET_PASSWORD}"
  connections:                       # only where the names differ
    erp: ERP (read only)             # database here -> connection in Superset
```

Superset must already have a connection to the database. Truejoin names that
connection when it publishes; it does not send, and does not keep, the
database's address or password. In production the address must be `https`
and `verify_tls` must stay on.

### The Superset account

The account needs these permissions and no more (found by removing each in
turn against Superset 6.1; every one of them turned out to be needed):

| Permission | On | For |
|---|---|---|
| `can read` | `SecurityRestApi` | the CSRF token |
| `can import` | `ImportExportRestApi` | sending the dashboard |
| `can read` | `Database` | finding the connection by name |
| `can read`, `can write` | `Dataset`, `Chart`, `Dashboard` | reading back; removing charts and unpublishing |
| `database access` | each connection it publishes through | running the charts' queries |

It does not need to be an admin, and it does not need `can write` on
`Database`. Without that, Superset will not tell it which database account a
connection uses, so the `GRANT` statements Truejoin prints name the account as
a placeholder.

Publish with **one account**. Superset lets an account write over a dataset,
chart or dashboard only if it owns it (or is an admin): a dashboard published
by one account cannot be updated by another until that one is made an owner.

The account signs in to Superset's API with a name and a password (`provider:
db` or `ldap`). A Superset that signs people in through OIDC only still needs
such an account for this; that set-up has not been tried here.

## Find a profile

```bash
truejoin dashboard auto -d erp
```

This reads the database's catalog and asks it for counts and sums (no rows
are copied). When Truejoin holds an **approved** catalog of the database (the
console's Catalog screen), that is read too: a relationship it verified
links two tables the database declares no key between, once the data here
bears it out (every value of the column is a key of the other table), and the
profile says that part rests on `catalog`; the reviewed tables' human names
title the dashboard and its breakdowns ("Satış temsilcisi" for `personel`). Two
breakdowns of one title say which way they come ("Bölge (İl)" is the region of
the customer's city, "Bölge (Satış temsilcisi)" the rep's). A draft catalog is
not read. Then:

1. lists the tables a dashboard could be made from, with why: a table with
   amounts and a date, or the lines of one (`order lines, lines of orders
   through order_id`). You pick one.
2. drafts a profile: how the lines reach their document, which column tells
   rows apart, the date, the amount (the line column the document's own total
   is made of), a quantity, and up to four breakdowns chosen by how they split
   the rows that count. A breakdown may be up to three tables away (a line's
   product, its model, the model's category). Two that put the same rows
   together (a code and its name) are one: the first is chosen and the other
   is listed beside it.
3. asks what the data cannot say, with what each choice comes to:

    ```text
    Which values of state count?
      1. sale  (39 rows, comes to 27,660.50)
      2. draft  (8 rows, comes to 5,470)
      3. sent  (3 rows, comes to 1,740)
    ```

    Besides which states count: which of two currencies is the company's, or
    which way a rate goes, when amounts are in several; which date, when
    there are several.
4. asks which currency the amount is in, where no column says it. Enter leaves
   it unsaid: the amounts are then bare numbers. For one that is not listed,
   write `unit: "'SEK'"` under `measure_1` in the file. What you say is part of
   what is certified, and holds for every database the profile is published
   from: where one keeps its books in another currency, find its own.
5. asks what the dashboard should answer, from a menu worked out from the
   data ([below](#what-the-dashboard-answers)). Enter keeps the ticked lines,
   which make the usual dashboard.
6. shows the profile on one screen, each part with what it rests on
   (`[schema]`, `[data]`, `[reconciliation]`, `[human]`), and runs the checks.
7. writes the profile to a file, certified if you say so and no check says
   stop.

Nothing is published by this command. It knows no product by name: it works
from the shape of the tables and from the figures.

What it does not get right by itself, and what to do: the breakdowns are the
ones that split the data best, which may not be the ones you want: pick others
from the menu (with `--no-input` the ticked ones stay; edit the file). And it
cannot tell which way a currency rate goes: it asks.

Where no column keeps a line's amount, it offers what the amount may be made
of: a price times a quantity, less a discount. Other shapes (a percentage off,
a price per 100 units, a weight less tare) are tried against the documents'
totals and offered, first, only when the totals bear one out. One that holds
only for the lines of one kind (an invoice's goods, not its deposits) keeps to
those lines when you pick it.

A fixed-point column with nothing after the point (`NUMBER(8)`) is read as a
whole number, as Oracle declares its keys. Where a table keeps no amount with
decimals, such a column is an amount (yen as `NUMERIC(12,0)`) when its values
go beyond every other table's keys. A table that also keeps a rate with
decimals is not covered: its whole amounts are not found.

**To see it on made-up data**, `scripts/dashboard-demo/` in the repository
starts a PostgreSQL with a wholesaler's sales and a Superset beside it (`make
dashboard-demo-up`), then runs these two commands (`make dashboard-demo`).

**How far to trust it.** On the two products it was developed against it
finds the table, the date, the amounts and the rows that count with one to
three questions. On three schemas it had never been run on (run once, on
2026-12-20; none of them declares a foreign key and all key their tables by
number) it did not meet its own thresholds: it found the fact table in two
of three, the date and the amounts in one, the rows that count in none, and
no breakdown from another table. Where foreign keys are not declared, read
the draft as a starting point and check its conditions and its joins.

**A database that declares no foreign keys.** With text keys, a column whose
every value is a key of another table points at it. With number keys that
shows nothing (a small number is a key of every long table), so what the
data cannot show is asked before the profile is drafted
([ADR 17](adr/0017-asked-not-guessed.md)):

```text
Are the rows of sale_order_line lines of a document?
  1. of sale_order, through order_id  (8 rows)
  2. no: each row stands by itself
Answer [1]: 1

sale_order_line and sale_order declare no foreign key. Every value of these
columns is a key of the table beside it, which may be chance. Which are right?
 *1. product_id of sale_order_line is a product_product  (reaches 100% of its rows, and is named after its key)
  2. product_id of sale_order_line is a product_template  (reaches 100% of its rows, and is named after its key)
  3. product_id of sale_order_line is a sale_order  (reaches 50% of its rows)
 *4. company_id of sale_order is a res_company  (reaches 100% of its rows, and is named after its key)
  5. company_id of sale_order is a crm_team  (reaches 100% of its rows)
  6. company_id of sale_order is a product_category  (reaches 100% of its rows)
 *7. team_id of sale_order is a crm_team  (reaches 100% of its rows, and is named after its key)
  8. team_id of sale_order is a product_category  (reaches 100% of its rows)
  9. team_id of sale_order is a res_company  (reaches 100% of its rows)
Answer (numbers, comma-separated; 0 for none) [1,4,7]:
```

- Lines that add up to their document's own total are not asked about: that
  shows whose they are.
- A starred line is what the column's name says. It is a suggestion: on one
  schema it was right 97 times in 100, on three others it found nothing.
- The same list goes one step on: for the tables those columns most likely
  point at, what their own columns point at (a customer's country), the
  likeliest table for each. Confirming one of these does nothing unless the
  link that leads there is confirmed too.
- What you confirm is written into the profile as said by a person. Further
  on than that, links are still supposed by name, and the draft says which
  breakdowns came that way.
- Which columns say whether a row counts is asked too, as one list to tick
  from the document's columns and the lines' own (a state, a cancelled flag,
  a kind of line); each one ticked is followed by which of its values count.
  Tick none and every row counts.
- Where no column is shown to be the amount of a row (none adds up to a
  document's total, none is the product of two others), the amount may not
  be kept at all. You are asked what it is made of: a price times a number of
  pieces, and that less a discount, each with what it comes to.
- Where several values of a column count, you are asked last, once, whether
  rows with any of them take away from the total (returns, credit notes).
  The data does not say; the amount of those rows is then shown negative.

With `--no-input` the starred lines and the first document are taken, and
the draft is to be read with that in mind.

`--table` names the fact table; `--no-input` asks nothing and writes a draft
with the questions left open.

### What the dashboard answers

The menu holds one line for every question the settled rows, amounts and date
can answer, by subject. A line is a chart:

| Line | Drawn as | Offered when |
|---|---|---|
| `Amount, in total` | a big number | always |
| `Amount per month` (week, quarter, year) | a line | the rows span three such periods |
| `Amount by Region` | a bar; a table beyond 30 values | the breakdown has two values among the rows that count |
| `Share of Amount by Region` | a pie | two to six values, and an amount that adds up: no average, no count of documents |
| `All figures side by side by Region` | a table | the breakdown has two values |
| `Amount, last month against the same month a year before` (or `the month before`) | a table of one row: that month, the earlier one, the difference | the rows hold the whole of both months |
| `Amount by Region, last month against …` | a table, what moved most first, up or down | the same, and the breakdown has two values |
| `Filter by Region (no chart)` | nothing: a filter for the reader | the breakdown has two values |

What is measured is the profile's amounts, the number of rows, the number of
documents and the average per document. What is not offered is said, with the
reason. At most twelve charts and four breakdowns are taken. A join that only a
dropped breakdown needed is dropped with it.

What you pick is the profile's **plan**
([ADR 19](adr/0019-dashboards-from-a-need.md)). It holds names, never an
expression, so choosing other charts over the same breakdowns does not reopen
the certification; taking another breakdown does. `--name "Monthly"` names the
dashboard: a second plan over the same table is then kept and published beside
the first. Without a name it takes the place of the dashboard that has none.

**A comparison is of whole months.** Last month is the last one that is over;
the month still running is in no comparison. It is held against the same month
a year before when the rows reach that far back, otherwise against the month
before it. Which of the two is settled when the line is picked, and the title
says it. The months move on by themselves: the database works them out from
its own date each time the dashboard is opened. A period picked on the page
does not move them; its other filters do narrow them. A month counts as whole
when the rows come within a week of its ends. The difference is an amount: no
percentage is shown, since there is none where the earlier month is empty.

#### In your own words

With `settings.dashboards.match_text: true` you may write what the dashboard
should tell instead of reading the menu: above it in the console, or with
`dashboard auto -d <database> --need "How do sales run month by month, and
which customers buy most?"`. The reasoning model (`settings.llm`) ticks the
lines that say it. The menu then stands as before, for you to change.

Every part of the text gets one of three answers: the lines that say it; a
question, where a word rests on you ("active customer"), to be answered by
writing what it means and matching again; or the reason nothing says it: the
database does not hold it, it counts rows the dashboard leaves out (a
cancellation rate), it is in a table the dashboard does not read, or no line
works it out (a forecast). What stays open is shown again before you certify
and is kept with the profile.

The model is sent your text, the menu, and the names of the tables and columns
behind it; never a row, nor the values a condition compares with. It answers
with line numbers: it writes no SQL, no title and no chart. The console names
the model, and says when it is outside your own servers.

**It is off by default: measure your own model first.** The thresholds
(`bench/needs/thresholds.yaml`) were written before the code. On 2026-12-21
Claude Sonnet met them, answering through agents rather than over its API: all
of 22 needs over the twenty requests used while developing, and 9 of 10 over
the ten set aside, the same in three runs, with nothing answered that has no
answer. The one missed, "are sales to Europe rising from month to month", got
last month against a year before instead of the line per month. Thirty requests
written by one person are few, and a small local model may do much worse:

```bash
uv run --frozen --extra llm python -m bench.needs.run --provider ollama --model NAME --base-url http://HOST:11434
```

### The second time

A certified profile is kept (`settings.dashboards.storage_path`, `./profiles`
by default) with a fingerprint of the tables it reads: their names, their
columns and each column's kind. No database name and no row is in it.

When `dashboard auto` meets a database whose tables give the same
fingerprint, it does not ask the questions again:

```text
A profile for order_line is on file (postgres-order-line-2727e595cbe2), certified
by ayse on 2026-12-19 after 2 question(s): the tables it reads are the same here.
```

The profile is a draft again on the new database: its checks run on that
database's own data, and only then are you asked, once, whether to certify
it. If a check says stop (an installation that was changed, or data that does
not behave the same), the kept profile is set aside and the database is
looked at afresh.

The plan is reused with its profile. A line the new database does not bear out
(too few periods, a breakdown with one value) is dropped, and said.

`--yes` certifies without asking, and only when the tables the profile reads
are the same in every column. Where they merely have every column the profile
needs (an installation with columns of its own), you are asked. `--fresh`
ignores what is kept.

```bash
truejoin profile list            # what is kept
truejoin profile show <name>     # as a file
truejoin profile forget <name>
```

**A certification belongs to the installation that made it.** A profile file
that was certified somewhere else is a draft here: `dashboard publish` refuses
it until `profile certify` is run here, which runs the checks on this
database.

## From the console

The same walk is on the console's **Administration** screen, under
**Dashboards** (`/ui#admin/dashboards`), for a key or user with the `admin`
permission:

1. **Find a dashboard**, pick the database, **Start**. The same questions are
   asked, one at a time, each choice with what it comes to, the menu last; **Change** goes
   back to an answer. Closing the panel keeps the walk: it opens again where
   it was left. A dashboard certified on the same tables is listed first and
   can be published with no question asked.
2. The dashboard is previewed: every chart it will have, laid out as in Superset,
   with figures worked out at the source now (long lists cut to five; a chart the
   database does not answer within twenty seconds in all is left without). Under
   it are the checks that ask for a look; what the profile reads, with what each
   part rests on, and every check open below.
   Give it a **Name of the dashboard** to keep a second one over the same table.
   **Certify and keep** certifies it in the signed-in name and keeps it in
   `settings.dashboards.storage_path`, where `dashboard auto` finds it too.
3. Under **Certified profiles**, **Publish** says what Superset holds now,
   publishes with the same trial and comparison as the command, and shows the
   totals at the source and a link to the dashboard. A dashboard changed in
   Superset is listed and written over only with **Write over it**. Published
   again without a title, by either way, a dashboard keeps the one it has.
   Amounts are shown in their currency: the one all the rows that count hold
   as an ISO code (`TRY`), or the one you said when asked.
   Certifying goes on to publishing in the same panel; close it to publish
   later. The list says where each profile is published, as Superset answers, with a
   link to it; a copy made with `--copy` is not listed.

**Change charts**, beside a certified profile, changes what its dashboard
shows without the walk: the answers it was made with are kept with it and given
again, and the menu opens with today's charts ticked. Certifying takes the place
of the profile it was changed from (under another name, both are kept), and
publishing updates the same dashboard. The command is `dashboard auto -d
<database> --change <name>`, by the name `profile list` gives. Where the
database no longer asks the same (a new order state, a choice that is gone), the
rest is asked again. A profile kept from a file, or before answers were kept, is
asked everything once more.

In a Turkish console the questions, notes and checks are in Turkish too; the
names and values in them stay as the database has them.

The server keeps no conversation: each step sends every answer so far, and
each answer names its question, how many choices it had and what the picked
ones said, so an answer is never applied to another question or choice when
the data changed between two steps (the step answers 409 and the walk starts
again). Certifying names the digest of the profile that was shown. Every step reads the
database again, as `dashboard auto` does once. The routes are under
`{api_prefix}/dashboards` (`dashboards` is a reserved database name), all
need `admin` and refuse a caller with row rules or masked columns (the walk
reads every row), and outside development they refuse to write while
authentication is off. Which Superset, and as whom, stays in the
configuration file.

## A profile

```yaml
format: truejoin-profile/0
pattern: transactions@0.1.0
dialect: postgres                      # postgres | mysql | tsql | oracle
fact: {alias: l, table: order_line}
joins:
  - {alias: o, table: orders, match: {id: l.order_id}, type: inner}
  - {alias: p, table: product, match: {id: l.product_id}}
filters:
  - expr: o.state = 'confirmed'
    reason: {en: Drafts and cancelled orders are not revenue}
header: {alias: o, total: o.amount_untaxed}   # optional: what each document says it adds up to
roles:
  row_id: {expr: l.id}
  document_id: {expr: o.id, title: {en: Orders}}
  date: {expr: CAST(o.ordered_at AS DATE), title: {en: Order date}}
  measure_1: {expr: l.amount, title: {en: Revenue}, unit: o.currency}   # unit is optional
  dimension_1: {expr: p.category, title: {en: Category}}
```

Expressions are scalar SQL over the profile's own tables, in the database's
dialect. Anything else (a subquery, a function outside a short list, a second
statement) is refused: the SELECT a profile stands for runs on your database.

## Check, certify, publish

```bash
truejoin profile check     -d erp -f sales.yaml   # asks the database; changes nothing
truejoin profile certify   -d erp -f sales.yaml   # writes the certification into the file
truejoin dashboard publish -d erp -f sales.yaml --dry-run
truejoin dashboard publish -d erp -f sales.yaml
truejoin dashboard status  -d erp -f sales.yaml
truejoin dashboard unpublish -d erp -f sales.yaml
```

**Check** asks the database a few aggregate questions (three queries, one row
each; no rows are fetched): does a join repeat rows, do the lines add up to
their documents, how much does each condition leave out, is one measure in
more than one unit, how many rows have no label, what dates are covered. A
`STOP` keeps the profile a draft.

**Certify** records who approved the profile as it reads now. Change a table,
a join, a condition or an expression afterwards and it is a draft again;
reword a title and it is not. A `STOP` can be accepted by name
(`--accept header_matches_lines`); the acceptance is kept in the file.

**Publish** refuses a draft (unless `--draft`) and runs the checks again. It
then publishes a **trial** dashboard under an address of its own, runs every
chart's query through Superset, compares Superset's totals with the
database's own, and removes the trial. Only when all of that held is the real
dashboard written. A publication that fails leaves the dashboard people use
exactly as it was.

It also stops when a column the profile reads has changed its kind since the
profile was certified (a date that became text): the queries might still run
and mean something else.

Publishing twice updates the same dashboard. If someone **changed the
dashboard in Superset** since, publishing stops and says what changed:

```text
Not published: the dashboard was changed in Superset.
  - chart 'Revenue over time' was changed
Use --force to write over it, or --copy NAME to publish beside it.
```

Charts a newer profile no longer draws are removed. Charts a person added in
Superset are never removed.
