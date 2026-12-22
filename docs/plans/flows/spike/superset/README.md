# spike/superset: Superset reading through Truejoin, each user as themselves

Working reference for `../../ANALIZ.md` §3b. Not product code; nothing here is in the package.
Run on 2026-12-22 against product code as on `main` @ `d84e1a0`; its outputs are in `../../evidence/`.

What ran:

- **PostgreSQL 16** with `docker/smoke/init.sql` (tenant `a`: 3 rows, 350.00; tenant `b`: 1 row, 999.00)
  and an empty database for Superset's own data.
- **Truejoin** from source: `truejoin serve -c truejoin-config.yaml --port 8765`, with the approved
  catalog of `scripts/demo/catalogs/smoke`. Three sample keys: `ayse` (rows of tenant `a`),
  `burak` (rows of tenant `b`), `admin`.
- **Apache Superset 6.1.0** in a virtual environment of its own (Python 3.11,
  `uv pip install apache-superset==6.1.0 psycopg2-binary -c <the name==version lines of its
  requirements/base.txt>`), started with `SUPERSET_CONFIG_PATH=superset_config.py
  PYTHONPATH=<this folder> superset run -p 8088 --with-threads`.

Files:

- `truejoin_sa.py`: a DB-API module and a SQLAlchemy 1.4 dialect; every statement goes to
  Truejoin's `POST /olap/query` with a key.
- `superset_config.py`: registers the dialect; `DB_CONNECTION_MUTATOR` puts the key of the user
  who asked into the connection. The table of keys stands in for an identity Truejoin does not
  take yet.
- `trial.py`: one dataset, one question, three users. `trial2.py`: a masked column, a user with no
  key, two saved charts. `trial3.py plain|impersonate`: the result cache, with
  `TRIAL_CACHE=1` and `TRIAL_CACHE_IMPERSONATION=1` in Superset's environment.
- `shots.py`: the screenshots (Playwright, headless Chrome), one sign-in per user.
