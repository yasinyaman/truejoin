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
    Profiles are written by hand for now; discovering them from the database
    is the next step. One pattern ships (`transactions`). Tested against
    Superset 6.1 with PostgreSQL and MySQL/MariaDB sources; SQL Server and
    Oracle profiles compile but have not been published in a test.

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

**Publish** refuses a draft (unless `--draft`), runs the checks again, writes
one dataset, the charts and the dashboard, runs every chart's query through
Superset and compares Superset's totals with the database's own. A first
publication that fails any of that is removed again.

Publishing twice updates the same dashboard. If someone **changed the
dashboard in Superset** since, publishing stops and says what changed:

```text
Not published: the dashboard was changed in Superset.
  - chart 'Revenue over time' was changed
Use --force to write over it, or --copy NAME to publish beside it.
```

Charts a newer profile no longer draws are removed. Charts a person added in
Superset are never removed.
