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
title the breakdowns ("Satış temsilcisi" for `personel`). A draft catalog is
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
4. asks what to break the amounts down by: every breakdown it found, with
   how many values each has, the four it ranked first ticked. Those with few
   values become the bar charts; the others the "top" tables. Enter keeps the
   ticked ones; a join only a dropped breakdown needed is dropped with it.
5. shows the profile on one screen, each part with what it rests on
   (`[schema]`, `[data]`, `[reconciliation]`, `[human]`), and runs the checks.
6. writes the profile to a file, certified if you say so and no check says
   stop.

Nothing is published by this command. It knows no product by name: it works
from the shape of the tables and from the figures.

What it does not get right by itself, and what to do: the breakdowns are the
ones that split the data best, which may not be the ones you want: pick others
when it asks (with `--no-input` the ticked ones stay; edit the file). And it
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
   asked, one at a time, each choice with what it comes to; **Change** goes
   back to an answer.
2. The profile is shown with what each part rests on, and its checks.
   **Certify and keep** certifies it in the signed-in name and keeps it in
   `settings.dashboards.storage_path`, where `dashboard auto` finds it too.
3. Under **Certified profiles**, **Publish** says what Superset holds now,
   publishes with the same trial and comparison as the command, and shows the
   totals at the source and a link to the dashboard. A dashboard changed in
   Superset is listed and written over only with **Write over it**.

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
