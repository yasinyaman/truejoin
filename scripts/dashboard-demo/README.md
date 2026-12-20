# From a database to a Superset dashboard

A database Truejoin has never seen, a Superset beside it, and the two commands
that turn one into a dashboard on the other. Everything runs on your machine;
the data is made up.

| File | What it is |
|---|---|
| `docker-compose.yml` | The PostgreSQL, Superset 6.1, and Truejoin built from this checkout |
| `satis.sql` | A made-up wholesaler's sales: 8 tables, about 4,700 orders and 14,000 lines over two years. The same rows on every load |
| `roles.sql` | Two accounts that may only read the sales: one for Truejoin, one for Superset |
| `config.yaml` | Truejoin's side: the database, the Superset, Turkish titles |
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
3. **What to break the amounts down by.** Everything it found, three tables
   away at most, with how many values each has; the four it ranked first are
   ticked. For the demo, `5,7,8,2` (product group, customer segment, city,
   sales rep) reads well.
4. **Whether to certify the profile.** Say `y`: only a certified profile is
   published.

What it found without asking: the lines are the rows, not the orders; the
line amount is what the order's total is made of (checked on every order); the
joins, from the declared foreign keys. The profile is written to the `work`
volume and kept: a database with the same tables is not asked again.

Then open the link it prints (Superset: `admin` / `admin`). The totals it
prints are worked out at the source; the dashboard's must match them.

`make dashboard-demo-down` stops it and forgets everything.

## Before showing it

- Superset reads the dashboard's data with its own account (`satis_ss`), not
  through Truejoin: Truejoin's row rules, masks and audit do not apply to what
  Superset shows.
- The accounts are samples written in a public repository; the ports are bound
  to this machine. Do not point this setup at a real database.
- Not tried in the environment it was written in, which cannot pull images:
  the same SQL, configuration and commands were run there against a local
  PostgreSQL 16 and Superset 6.1.0. The Superset image is not pinned by digest.
