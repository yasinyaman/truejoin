# 15. A name outside the strict alphabet is taken only from the database's own catalog

- Status: Accepted
- Date: 2026-12-19

## Context

Every table and column name written into SQL passes `sanitize_identifier`:
letters, digits and underscores, plus what an engine adds (`$` and `#` on
Oracle). The double quote is never allowed, which is what makes a quoted
identifier unescapable. That rule assumes names look like `sale_order`.

Applications do not always name tables so. Frappe and ERPNext call a table
`tabSales Order`: 614 of the 707 tables of a stock ERPNext 15 have a space in
their name. With the rule as it was, the REST route of such a table answered
500 and an analytical query on it failed at the fetch (`Invalid SQL
identifier`), so most of that database could not be read at all.

Widening the alphabet is the wrong fix: a space is harmless, but the next
application will use a hyphen, a dot or a quote, and a pattern that allows
those allows an injection.

## Decision

A name the strict alphabet refuses is accepted only when it is, letter for
letter, a name the database's own catalog reported to this adapter.

- **The adapter remembers what its introspection returned** (`get_tables`, and
  a table's columns from `get_table_schema`), in its own query builder
  (`SafeQueryBuilder.report`). The builder is per adapter, not per class: one
  database's names say nothing about another's.
- **`quote` tries the strict rule first.** A name that passes is quoted
  exactly as before, folded on Oracle as before. Only a name that fails is
  looked up among the reported ones.
- **A reported name is quoted by doubling the closing quote inside it**
  (`"` to `""`, a backtick to two, `]` to `]]`), which is how each engine
  writes it. It is not folded: the catalog's spelling is the exact one.
- **Some names are refused even when reported:** empty, longer than 128
  characters, or holding a control character.
- **Nothing a caller sends widens the set.** A request's table or column
  name is still only ever compared with it.

## What was tried

- On PostgreSQL 16 and MariaDB 10.11, a table whose name holds the closing
  quote and a statement (`Sales Order"; DROP TABLE users; --`) was created,
  reported, read, sorted by a column with a space in its name, and streamed;
  the other table was still there afterwards, and the same text sent as a
  name the database had not reported was refused before any SQL was sent.
  The PostgreSQL case is an integration test.
- On a real ERPNext 15: `GET /tabSales Order` answers, and one statement over
  `tabSales Order Item` and `tabSales Order` returns the total ERPNext's own
  Sales Analytics report shows.

## Consequences

- A table that passes the strict rule behaves exactly as it did. This is the
  property the tests hold first.
- A name is usable only after the adapter has seen it. A table created while
  the server runs is read after the schema is read again, as it always was.
- **The OLAP tools that take a table name are not changed.** `describe_table`,
  `search_data`, `aggregate_data`, `list_metrics` and the schema route still
  refuse such a name (`Only alphanumeric, underscore, and dot allowed`),
  because they write names into DuckDB SQL unquoted. SQL a caller writes
  (`query_data`, `/olap/query`) reads these tables, quoted. Making the tools
  quote is a change of its own.
- **SQL Server and Oracle do not report names yet.** Their adapters share the
  builder, so the mechanism is there, but nothing registers a name: both need
  their drivers to be tested, which CI has and a laptop often has not.
- The sample reader quotes through the adapter, so catalog analysis can
  sample such a table.
