# From a database to a Superset dashboard

A database Truejoin has never seen, a Superset beside it, and the two commands
that turn one into a dashboard on the other. Everything runs on your machine;
the data is made up.

| File | What it is |
|---|---|
| `docker-compose.yml` | The PostgreSQL, Superset 6.1, and Truejoin built from this checkout: the commands, and the console beside Superset |
| `satis.sql` | A made-up wholesaler's sales: 8 tables, about 4,700 orders and 14,000 lines over two years. The same rows on every load. One key is not declared: `siparis.personel_id` |
| `roles.sql` | Two accounts that may only read the sales: one for Truejoin, one for Superset |
| `catalogs/`, `make_catalog.py` | Truejoin's approved catalog of the sales database: names, descriptions, verified relationships (below) |
| `config.yaml` | The commands' side: the database, the Superset, Turkish titles |
| `console.yaml` | The console's side: no database (it is added from the console), the same Superset, the sample key |
| `check.py` | The console's routes end to end against the running setup (`make dashboard-demo-check`) |
| `film/` | The film of all this, in eight parts (below) |
| `Dockerfile.superset`, `superset_config.py` | Superset with the PostgreSQL driver, keeping its own data in the same PostgreSQL |

## Run it

```bash
make dashboard-demo-up     # the database and Superset; the first start takes a few minutes
make dashboard-demo        # find the dashboard (it asks), then publish it
```

`make dashboard-demo` runs `truejoin dashboard auto` and then `truejoin
dashboard publish` in a container. The first asks what the data cannot say:

1. **Which orders count.** The status column's values, each with how many rows
   and how much money it comes to: pick `onaylandi` (confirmed).
2. **Which date is the sale's.** The order date or when the record was made.
3. **Which currency the amounts are in.** No column says it: pick `TRY`.
4. **What the dashboard should answer.** A menu by subject: totals, over time,
   and one group for each breakdown it found (three tables away at most), with
   how many values it has. Each line is a chart; the ticked ones make the usual
   dashboard. For the demo, the amount by product group, customer segment, city
   and sales rep in place of the ticked breakdowns reads well.
5. **Whether to certify the profile.** Say `y`: only a certified profile is
   published.

What it found without asking: the lines are the rows, not the orders; the
line amount is what the order's total is made of (checked on every order); the
joins, from the declared foreign keys and the approved catalog (below). The profile is written to the `work`
volume and kept: a database with the same tables is not asked again.

Then open the link it prints (Superset: `admin` / `admin`). The totals it
prints are worked out at the source; the dashboard's must match them.

`make dashboard-demo-down` stops it and forgets everything, the kept profiles
with it.

## The catalog

`satis.sql` does not declare what `siparis.personel_id` points at. Truejoin's
approved catalog of the database does (`catalogs/satis`): the relationship to
`personel`, verified, and every table's name and description in Turkish and
English. Discovery reads an approved catalog, and only an approved one: the
relationship links the sales rep once the data bears it out (each value is a
`personel` id), its join is marked `catalog`, and the tables' names title the
breakdowns ("Satış temsilcisi", "Ürün grubu"). Without it, the sales rep would
not be offered at all.

The catalog would come from `truejoin catalog analyze` with a model, then a
reviewer's approval; here `make_catalog.py` writes what that leaves behind,
without a model, and a test holds the checked-in copy to it. The console copies
it into the `work` volume on its first start, where its **Catalog** screen shows
it and the commands read it too.

## From the console

`make dashboard-demo-up` also serves the console, at
http://localhost:8000/ui. Paste the key from `console.yaml`
(`demo-dashboards-admin-7d2c5e91`). The console starts with no database: add it
under **Administration › Databases › Add a database** (name `satis`, PostgreSQL,
host `db`, port `5432`, database `satis`, user and password `satis_tj`), then
open **Dashboards** and press **Find a dashboard**: the same
questions, one at a time, with the same answers as above, then **Certify and
keep**, then **Publish** in the list. The console and the commands keep
profiles in the same place, so one certified in either is found by both.

Superset's own settings (`superset:` in `console.yaml`) stay in the file; the
console's **Settings** page shows them read-only. Before publishing, the
console lists the grants Superset's account needs on the tables.

`make dashboard-demo-check` starts everything afresh, adds the database over
the console's routes, does the rest over them too (find, certify, publish, publish again, unpublish), checks
Superset's totals against the database asked directly and the dashboard
through Superset's own API, removes the database, and takes it all down again.

## The film

`film/make.sh` films the whole road in eight parts, in English, against this
setup as it answers: the setup taken down and started (a real terminal session,
`terminal.py`), the database added in the console, its approved catalog,
Superset's settings and its own connection, discovery and certification, publishing, the dashboard in
Superset with a filter applied, then a chart changed in Superset by hand (its screens refuse, its API
takes it, in a terminal), found and written over, the audit trail, removal. Nothing is drawn or edited; the
captions are `film/captions.js`, with their Turkish beside them.

```bash
make dashboard-demo-up              # once: builds the images
bash scripts/dashboard-demo/film/make.sh
```

It needs Node with Playwright and Chromium, `ffmpeg`, and npm's registry once (xterm.js,
installed into `demo-out/`). It writes `demo-out/dashboard-film.mp4`, one
`dashboard-film-0N-<part>.mp4` per part, and `demo-out/dashboard-film.tr.md`:
each caption in Turkish with its time. The setup is left running, with the
database added and nothing published.

## Before showing it

- Superset reads the dashboard's data with its own account (`satis_ss`), not
  through Truejoin: Truejoin's row rules, masks and audit do not apply to what
  Superset shows.
- The accounts are samples written in a public repository; the ports are bound
  to this machine. Do not point this setup at a real database.
- Run on 2026-12-20 with Docker: `make dashboard-demo` and the console's walk
  (in a browser, and `check.py`) published the same profile, with Superset's
  totals equal to the database's (35,512,190.25 over 11,939 lines of 3,996
  orders). The Superset image is not pinned by digest.
