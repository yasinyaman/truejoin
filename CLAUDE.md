# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# truejoin

One package (`truejoin`; distribution `truejoin`, repository github.com/yasinyaman/truejoin) made from
three projects with their histories: **Warp** (DB → governed REST/OpenAPI + LLM
catalog with draft/review/approve), **Fusion** (DuckDB in-memory OLAP + 18 LLM
tools over REST/MCP/SDK) and **Stargate** (OpenAPI → MCP converter). Target:
one process, one config, one CLI, one image, on-prem (KVKK, Oracle/SQL Server).
The phased plan and the Auto Ontology patterns being ported are recorded in
`CHANGELOG.md` and `docs/`.

## Commands

- Install: `uv sync --all-extras`
- Test: `uv run --frozen pytest` (Docker-backed suite: `uv run pytest tests -m integration`, which
  starts PostgreSQL and MySQL; SQL Server and Oracle run in containers with their ODBC drivers:
  `make it-up`, `make it`, `make it-down`, see `docker/it/README.md`. It needs about 10 GB of
  Docker disk and passed on 2026-11-05: 34 on the host, 36 in the runner.) `addopts` holds
  `-m "not integration"`, so a plain run skips them; a later `-m integration` overrides it.
- One test: `uv run --frozen pytest tests/fusion/architecture/test_dependency_rules.py -q`, or
  `path::test_name`, or `-k <expr>`. `bench/tests` is outside `testpaths`: run it on its own
  (`uv run --frozen pytest bench/tests`), as CI does.
- Bench, with a model: `python -m bench.assistant_eval`, `bench.assistant_compare`,
  `bench.heldout_report`, `bench.redteam`, `bench.live_adapters` (each `--provider --model
  [--base-url]`; keys from `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`). Where
  `ANTHROPIC_BASE_URL` is set for something else, pass `--base-url https://api.anthropic.com`.
- Coverage gate: `uv run --frozen pytest --cov=truejoin` fails under 80% (`fail_under`, CI on 3.12 and 3.13).
- Lint: `uv run --frozen ruff check truejoin tests bench demo scripts` and `ruff format --check ...`
  (`make format` fixes both; `make lint` also runs mypy)
- Types: `uv run --frozen mypy truejoin` (strict on `domain`, `ports`, `application`)
- Lock check: `uv lock --check`. After changing a dependency in `pyproject.toml`: `uv lock`
  (`make lock`), and commit both files together.
- Docs: `uv run --frozen mkdocs build --strict` (`make docs`): a warning fails it, and CI runs it.
- What CI holds a change to (`ci.yml`): tests and the coverage gate on 3.12 and 3.13, `bench/tests`,
  integration on PostgreSQL, MySQL and Oracle in thin mode (the ODBC engines skip there), ruff,
  mypy, the lock check, `make helm-check`, the docs build, `make smoke`, `make demo-check`, and
  `pip-audit` against the locked runtime set. `nightly.yml` adds SQL Server and Oracle's ODBC
  route with their drivers required, the image built with no network, and the planted-instruction
  scenarios put to a real model (`bench.redteam`, only when `ANTHROPIC_API_KEY` is set).
- pytest is strict: an unknown marker fails, an unexpected pass of an `xfail` fails, and a
  `DeprecationWarning` raised from `truejoin.*` is an error.
- SQL Server or Oracle on a server of your own: `WARP_REQUIRE_MSSQL=1 WARP_MSSQL_HOST=...
  WARP_MSSQL_PASSWORD=... uv run --frozen pytest tests -m integration -k "mssql or SqlServer"`
  (Oracle: `WARP_ORACLE_*`, `-k oracle`; thin mode needs no driver, and `WARP_REQUIRE_ORACLE=1`
  makes its ODBC route fail when the driver is missing). Without `WARP_REQUIRE_MSSQL=1` a missing
  ODBC driver skips every SQL Server test and the run still passes; `-k mssql` alone misses
  `TestSqlServer` in `test_query_history.py`.
- PostgreSQL where Docker cannot be had: `WARP_POSTGRES_HOST=... WARP_POSTGRES_USER=...
  WARP_POSTGRES_PASSWORD=... WARP_POSTGRES_DATABASE=... uv run --frozen pytest
  tests/warp/integration/test_postgres_adapter.py -m integration` runs the adapter's tests against a
  server of your own (the user must be able to create tables, schemas and roles there). The
  query-history tests still start their own container.
  `WARP_MYSQL_HOST` (with `_PORT` / `_USER` / `_PASSWORD` / `_DATABASE`) does the same for the
  MySQL fixtures; `tests/dashboards/integration` uses both.
  `TRUEJOIN_SUPERSET_URL` / `_USER` / `_PASSWORD` with `TRUEJOIN_SUPERSET_PG` and
  `TRUEJOIN_SUPERSET_MYSQL` (names of Superset connections to those same databases; optionally
  `TRUEJOIN_SUPERSET_PG_NOREAD`, one whose account may not read the tables) turn on
  the tests that publish to a real Superset.
- The Flows screen in a real browser: `tests/flows/integration/test_screen_smoke.py` (`-m integration`)
  serves the product on a PostgreSQL, opens a flow in a headless Chrome or Chromium and holds the
  content policy, the script errors and the drawn figures; the frame time is printed, not held. The
  browser reaches 127.0.0.1 and no other name, whatever proxy is set. The test is
  skipped where no browser is found: `TRUEJOIN_CHROME` names one, `TRUEJOIN_REQUIRE_BROWSER=1` makes
  the skip a failure. With the `WARP_POSTGRES_*` above it runs alone against a server of your own.
- Serve: `uv run truejoin serve -c config/database.yaml` — one process, one port (8000): the REST
  gateway under `settings.api_prefix`, OLAP at `/olap`, MCP (streamable HTTP) at `mcp.http_path`.
  `truejoin serve --transport stdio` runs the MCP tools alone. The ASGI target is `truejoin.main:app`.
  `config/database.yaml` is the minimal file (both console stores on: set `TRUEJOIN_SECRET_KEY`);
  `config/reference.yaml` lists every setting; `truejoin config import` moves a full file to the console.
- Catalog: `uv run truejoin catalog -c config/database.yaml {analyze,review,approve,suggest,certify,export,import,list,info,enrich-openapi,pipeline}`
- Converter: `uv run truejoin mcp {convert,info,formats}` (generic OpenAPI/Postman → MCP definition)
- Config: `uv run truejoin config validate [--production]`, `uv run truejoin config show` (secrets masked)
- Users: `uv run truejoin users {list,add,passwd,disable,enable} -c <config>` (`add NAME --permission …
  --display --tenant --password`): the first local administrator, and getting back in; the store is
  `settings.auth.users.store`. `config validate` also refuses a console store without its key.
- Flows: `uv run truejoin flow {check,certify,list,show,presets}` (`check|certify -d <database> -f flow.yaml`,
  `certify --by NAME --accept CHECK`; `-c` stands before the subcommand): certified flows, kept in
  `settings.flows.storage_path`. `presets` lists the presets of counting rules a definition may name
  (the package's and those in `settings.flows.presets_path`) and the files that give none, each with
  why; it exits 0 either way. Guide: `docs/docs/flows.md`.
- Pilot: `uv run truejoin pilot run questions.yaml --as <key> [--with-questions]` (report: ids, counts,
  verdicts; never values or SQL) and `truejoin pilot compare "<question>" --as a --as b`. Guide:
  `docs/docs/pilot.md`; example reports: `python -m bench.pilot` → `bench/results-pilot/`.
- Sample setup: `make demo-up` (`docker compose -f scripts/demo/docker-compose.yml up --build -d
  --wait`): a PostgreSQL (`smoke`) and a MySQL (`crm`) with made-up data and the image built from the
  checkout, every console page on, at http://localhost:8000/ui, bound to this machine (the keys in
  `scripts/demo/config.yaml` are public samples). `python3 scripts/demo/report.py --as tenant_a`
  writes a report joined from the two databases, as that key may read it; its catalogs are
  `scripts/demo/catalogs` (written by `make_catalog.py`, held current by a test). `make demo-check` starts it, runs `scripts/demo/check.py` and tears it down; CI
  does that on every pull request. From source: `scripts/demo/README.md`.
- Release: `make image`, `make wheelhouse` then `make image-offline` (no network), `make smoke`
  (the built image in production mode against a real PostgreSQL, 34 checks; run it before
  shipping), `make helm-check`, `make docs`.

Always validate with `uv run --frozen ...`; locked tool versions are newer than system installs.

## A proposal is proven before it is built

- A proposal (a design, a library, a protocol, a change of behaviour) is tried first, on the
  smallest thing that can show it, and built only after what was tried bears it out. The order
  is: try, show, then build. What could not be tried is said to be untried, in those words, and
  nothing is built on it.
- The evidence goes into the document that makes the proposal (an ADR, a plan's `ANALIZ.md`, its
  journal), beside the claim it supports: the figures and how they were measured, a diagram of
  what is proposed (Mermaid, in the document), a screenshot of what was seen, the script that
  produced it and its raw output. Scripts go under `docs/plans/<topic>/spike/`, pictures and
  outputs under `docs/plans/<topic>/evidence/`.
- A screenshot is taken from a run, never drawn, and says what ran (the command, the commit, the
  date). A diagram shows what is proposed; it is not evidence that it works.
- Thresholds are written before the measurement, and a threshold that is not met is reported as
  not met.
- A pull request that builds something names the evidence it rests on.

## A phase ends with a check of the whole

- A plan's phase is not finished when its last task is merged. Before the next phase is
  started, the system is checked as a whole on `main` as it then stands, and what was found
  is written where the plan is (`docs/plans/<topic>/evidence/phase-<name>.md`) with the
  commit, the date and the commands. The four parts below are all done, every phase.
- **Integration.** The full suite; `-m integration` on every engine there is a server for;
  `bench/tests`; `make smoke`; `make demo-check`; `bench.redteam` when the phase touched the
  assistant or gave it a tool. A run of CI on that commit counts when the report names it.
  What did not run (an engine with no server, a job only the nightly has) is said to be
  not run, in those words.
- **The whole, not the part.** The server is started on the sample setup and used as a person
  would use it, the phase's work together with what was there before: the console, the REST
  gateway, `/olap`, MCP, the commands. What is looked for is what does not agree: a figure two
  paths give differently, a page of the docs or a line of this file that says what the code
  does not do, a setting, a permission or an audit event that behaves unlike its neighbours.
  Behaviour nobody expected is a finding even when every test passes.
- **Review.** The phase's whole diff, from the commit the phase started at, is read by a
  reviewer who did not write it. A finding names the file and the line, what goes wrong and
  with which input.
- **Security.** Over the same diff and every way in it opened: who may call each new route,
  command and tool, and what a caller held to row rules or masks is given; a value written
  into SQL text; what reaches a log, an audit event, an error or a trace; a name that becomes
  a path; a secret in a file or an answer; `pip-audit` on the locked set; the licence of
  anything added.
- A finding is fixed in a pull request of its own, with a test that failed first, or it is
  named in the report as left, with the reason and the owner's acceptance. One that lets a
  caller read or change what they may not is fixed before anything else is built.
- The report ends with what was not checked.

## Layout

```
truejoin/
├── __init__.py (SDK), bootstrap.py (the one composition root: build_container, build_app,
│   build_olap, load_settings, convert_to_mcp), main.py (ASGI target), mcpgen.py (Stargate SDK),
│   runtime_mcpgen.py
├── domain/      olap/ (Fusion, whole)  gateway/ governance/ catalog/ (Warp, split)  mcp/ (Stargate)
│                dashboards/ (patterns, profiles)  flows/ (flow, rules, presets,
│                passed, checks, figures, windows, layout, icons)
│                settings_catalog.py (which settings are bootstrap, dangerous, secret)
├── ports/       flat: 46 Protocols in 33 modules (stores: key_store, user_store, settings_store,
│                database_store, profile_store, flow_store)
├── application/ olap/ (Fusion)  gateway/ catalog/ container.py (Warp)  mcpgen/ (Stargate)
│                dashboards/  flows/ (service: `Flows`, checker, reuse, statements, patience)
│                settings.py (the one Settings: databases, settings, olap, mcp; legacy env overlay)
│                settings_service.py access_keys.py local_users.py databases.py usage.py
├── adapters/outbound/  duckdb_store, sqlglot_*, memory_cache, threading_scheduler, registry,
│                       warp_inproc/ (GatewayLoop, InProcessSource: source type `warp`)
│                       warp_http/ (source type `warp-remote`)  db/ llm/ catalog_store/ export/
│                       audit/ yaml_config  mcp_gateway/ (Stargate parsers, httpx gateway)
│                       database_store/ key_store/ settings_store/ user_store/ (the console's files)
│                       dashboards/ flows/ (definitions as YAML, and their stores)  superset/  tracing/
├── adapters/inbound/   http/ (the app: lifespan, auth, gateway routes, olap.py mounts /olap + MCP)
│                         console/ (the /ui pages)  routes/ (audit catalog crud dashboards databases
│                         export flows keys query schema settings users)  oidc.py ldap.py sessions.py governance.py
│                       rest/ (olap_router factory)  mcp/ (curated server, mcp_sdk_host)
│                       cli/ (main.py: the `truejoin` tree; catalog.py, dashboards.py, flows.py,
│                         mcpgen.py, users.py)  sdk/
└── observability/      warp_logging.py
tests/{fusion,warp,stargate}/   origin suites    tests/{dashboards,flows}/    tests/unified/  settings + CLI    tests/e2e/  the single app
bench/  demo/  config/  docker/  docs/{origins,changelog}  docs/docs/{adr,…}  examples/mcpgen
```

## One process

- `GatewayLoop` is one daemon thread owning the asyncio loop the OLAP side's gateways live
  on. Sync code calls `loop.submit(coro)`; calling it from the loop thread raises. The HTTP
  routes keep their own gateways on the server's loop: two pools per database.
- OLAP handlers and MCP tools are plain `def` (threadpool / worker thread). Nothing on the loop
  thread calls back into the OLAP services; keep it that way.
- `InProcessSource.fetch_slice` streams through a `queue.Queue(maxsize=2)`; the loop task waits
  on an asyncio event, never on the queue. A value a column cannot take falls back to
  `fetch_slice_in_memory`; an unknown table or column raises before reaching the database.
- `SourceService` loads one source table at a time (`_loading`): staging tables share a name.
- What the OLAP side holds is read again every `olap.refresh_interval` seconds (300; 0 = never):
  `start_refreshing` in `_build` starts `refresh_all` on the scheduler's timer thread and the
  generation's stack stops it. One refresh at a time (`_refreshing`), also for
  `POST /olap/tables/{t}/refresh` (admin, unrestricted scope; **Reload** in the console).
- **The console speaks two languages.** Text written in a console script goes through `tr("...")`
  or ``tr`... ${x} ...` `` (i18n.js; Turkish in tr.js, built by `scripts/build_console_tr.py`). After
  adding text: add its Turkish (`scripts/console_tr/tr_*.py`), rebuild (`uv run --frozen python
  scripts/build_console_tr.py scripts/console_tr`: it imports `truejoin`), then `python
  scripts/console_i18n.py wrap`;
  `console_i18n.py check` exits 1 when a wrapped literal has no Turkish. Never pass a value
  from the server through `tr` (the settings' help, section, label and group names are the one
  exception: they are interface text, and the build fails when one has no Turkish). `wrap` wraps
  every literal the dictionary knows, so a badge's word is capitalised ("Key", "Draft"): a
  lower-case one would wrap an element id too. No local variable may be called `tr`.
  The dashboards' questions, notes and checks are the server's own sentences: they stay English
  (an answer names its choices by them) and `said()` shows the Turkish by template, from
  `scripts/console_tr/tr_e.py`; `tests/dashboards/test_said.py` fails on a reworded or new one
  that has none. Never pass a column's value through it.
- **The console has five screens, and every place an address.** Query, Catalog, Flows,
  Administration (Databases, Keys, Users, Audit, Settings: panes of `#view-admin`) and Docs. A screen registers
  itself with `page(name, {needs, area, open, stale})` (console.js); `navigate()` opens what the hash
  names (`#catalog/smoke/musteriler`, `#flows/<name>/<place or stage>`, `#admin/settings/masking`), `go()` moves there, `address()`
  keeps the hash in step with what a screen opens on its own, and `hashOf()` builds every link.
  `applyAccess()` hides what `/ui/access` does not allow (a hint: the routes still check); an address
  the caller may not open shows `#view-gate`. A side panel (`<nav>`) holds what to pick from; a form
  that makes something opens from the screen's head (`.page-head`) in `sidePanel()` (carbon.js).
- **The console is Carbon.** `el()` (console.js) turns `<button>` into `cds-button` (class gives the
  kind; `item`/`link` stay native) and `.badge` spans into `cds-tag` (carbon.js); use `ask()` for a
  confirmation, never `confirm()`. Colours come only from Carbon tokens (`--cds-*`, via console.css's
  own names); theme.js sets `cds-theme-zone-g10/g100`. New Carbon components: add the entry to
  `scripts/vendor_carbon.py` and re-vendor; the console test checks every imported chunk exists.
- **The console has a user guide, and a change to a screen changes the guide.** `console/guide.js`
  is the first group of the Docs screen (`#docs/guide-query/results`): a chapter per screen, a
  section per thing done there, shown for what the reader may open; its Turkish is
  `scripts/console_tr/tr_d.py`. Any work that changes what a screen shows or does (a new screen or
  action, a renamed label, a moved address, a changed flow or permission) updates the section about
  it in the same commit, in both languages. `test_console_guide.py` holds what it can: a label in
  `**bold**` must be one the dictionary has (bold is for a screen's labels and nothing else), a link
  must be a console address, and every `page()` needs a section that `covers` it. A sentence about
  behaviour is not tested: reread the section when the behaviour changes.
- **The README's film is two recordings, never drawn** (`scripts/demo/`, its README has the
  sequence), joined by `join.sh` into `truejoin-demo.mp4` and `.gif`. `record.js` films the console on the sample setup (`scripts/demo/config.yaml`);
  `claude-session.json` is a Claude Code session that ran, kept by `capture.js` and played by
  `replay.html`. When a screen a film shows changes, record it again; a session is asked again,
  never edited. The film is under `docs/docs/assets/` (public) and is held to a size by
  `tests/unified/test_packaging.py`.
- **Settings change at run time.** `SettingsService` (`application/settings_service.py`) lays the
  console's store over the file; `domain/settings_catalog.py` says what is bootstrap (file only),
  dangerous (typed confirmation) or secret. A change rebuilds the whole stack: `start_generation`
  builds on a shadow `FastAPI`, `swap` puts its routes in, `_retire` closes the old one later
  (`http/app.py`). Anything the lifespan builds belongs in `_build`, and must be closed by its
  stack; a new setting needs no live wiring, but a new bootstrap one belongs in `BOOTSTRAP`.
  Nothing starts on less than the console holds: when its settings do not fit the file,
  `build_container` raises `ConfigurationError`, which names the settings at fault
  (`SettingsMisfitError`), and a running generation goes on. The way back is the file: a path
  it writes is locked, and the console's value is skipped.
  A command runs on the merged settings: it takes them from `container.settings` (or
  `bootstrap.settings_to_run`), and only the functions named in
  `tests/unified/test_commands_use_console_settings.py` load the file's own (`cli/loading.py`).
- **Databases change at run time.** `LiveDatabases` (`http/app.py`) attaches and detaches a
  database added from the console (`database_store.path`): REST routes (recorded per database in
  `runtime.routes_of`, the admin routes moved back first), `settings.databases`, maskings and the
  OLAP source through `FusionApp.attach_database`. A new path that reads `settings.databases` or
  `runtime.gateways` must cope with the list changing; one that keeps a copy goes stale.
  Passwords live encrypted in the store (`EncryptedJsonDatabaseStore`, Fernet key in
  `TRUEJOIN_SECRET_KEY`) and never in an answer, log or audit event (`managed.scrub`).
- `/olap` and MCP sit behind `olap_guard` (`http/olap.py`): the `query` permission. Each request
  becomes an `AccessScope` (`domain/governance/access.py`): row policy, per-source masking, actor.
- **Every analytical read takes a scope.** `QueryService.sql(..., scope=)`, `SemanticService.run(...,
  scope=)`, `ToolService.for_scope(scope)`. A restricted scope goes through `_sql_scoped`: each table
  is replaced by a subquery with the row conditions and masks (`SqlglotAccessRewriter`), nothing is
  pushed down, the cache key is the rewritten SQL. The rewriter fails closed: what it cannot wrap
  (mv_*, slices by name, table functions) raises `GuardrailViolation`. A new path that returns rows
  must take the scope or refuse a restricted one (`ToolService._require_unrestricted`).
- What a table holds in all is not told to a caller its row rules bind: `list_sources` and
  `describe_table` answer `-1` for `row_count` and `row_estimate` (`ToolService._row_ruled`), as
  they hide other callers' slices. A new answer that carries a count of a whole table does the same.
- A condition or join key on a masked column must never narrow a fetch (`_scoped_shape`): the query
  compares the masked value, so fetching by the raw one would let a caller test guesses by counting.
- One `AuditEvent(action="query")` per analytical read, from `QueryService.record_access`. Names
  only, never SQL or values.
- No scope means unrestricted (the SDK). The MCP server behind HTTP reads the caller from a
  ContextVar set by `GuardedApp` and refuses when it is unset.

## Signing in

- Four ways in, all checked by `AuthManager` (`http/auth.py`): API keys (configured, or handed out
  from the console's Keys page), bearer tokens from an identity provider (`auth.oidc`, `http/oidc.py`), the
  directory (`auth.ldap`, `http/ldap.py`, presets lldap/openldap/active_directory/freeipa) and local
  users (`auth.users`, `application/local_users.py`, the console's Users page).
  A local user changes their own password from the account menu at the header's end.
- A password sign-in (directory or local) posts to `/ui/sign-in/password` and gets an HS256 token from
  `http/sessions.py`, keyed from `TRUEJOIN_SECRET_KEY` (by that name). A local name is only checked
  locally; any other goes to the directory. A local user's token carries the name and a fingerprint of
  the password hash, and is checked against the account on every use.
- User management is under `{api_prefix}/auth/users`, never `/users`: a database's own `users` table
  is served there. `auth` and `settings` are reserved database names (`domain/gateway/managed.py`).
- Whoever makes or changes a user follows the key rule (`domain/governance/keys.py`): nothing beyond
  what they hold, exactly their roles, nothing held to row rules, no account stronger than their own,
  and never their own account's lock-out.

## Grounding

- `SchemaCatalog.joins` is the `JoinGraph` (`domain/catalog/join_graph.py`): declared foreign keys
  from `TableSchema.foreign_keys`, single-column primary keys as known keys, plus what
  `set_relationships` adds from an approved catalog (`relationship_edges`: `verified is True` only,
  loaded once at startup by `http/olap.py::load_catalogs`).
- `QueryService._ground` runs right after validation, before the scoped/open split, so a repaired
  query is planned, wrapped in the caller's views and audited like the caller's own. Modes
  (`olap.grounding`): `off`, `advise` (verdicts ride on `QueryResult.grounding`), `repair` (fix or
  raise `QueryError("Grounding: ...")`; an unresolved verdict never runs).
- `SqlglotGrounder` accepts a join when both columns are in the same key class (`same_key`), judges
  only joins where a side is a known key, and repairs only what is mechanical: one candidate edge
  for `wrong_column`; one table in between, in the ON of an inner/left join, not yet in the query
  and not a shared parent, for `missing_bridge`.
- Value overlap (`SourceService.value_overlap`, three bounded reads per direction, memoised until
  the next refresh) vouches for a join only when one column is not a known key. Two keys of
  different things are never compared: serial ids overlap by coincidence. A masked column is never
  probed on a caller's behalf.
- `verify_relationships` (`application/catalog/relationship_pruning.py`) marks, never removes; a
  relationship with `verified is False` is hidden from agents (`joinable_relationships`).

## Term layer (`olap.terms`, on by default)

- A `Term` (`domain/catalog/terms.py`) is what people call a table, its columns and their stored
  values, plus `SqlAttribute` expressions. `extract_terms` writes one per table during catalog
  analysis (reasoning slot, only when `olap.terms` is on); the model can attach words only to names
  that exist. A certified term survives re-analysis (`carry_over`).
- **Nothing reads a term until it is certified.** `DatabaseCatalog.certified_terms` is the one
  door: approved catalog and `term.certified`. `approve_table` certifies the table's term (the
  reviewer just saw it); `approve_catalog` certifies nothing; `catalog approve --certify-terms`
  says so in words. An expression is certified apart from its term.
- `load_catalogs(..., terms=True)` hands each source's catalog to `SemanticService.use_catalog`.
  `model_for` is then configured, else catalog (`semantic_from_catalog`: keys are counted not
  summed, descriptions, certified expressions as `Measure.expression`), else inferred.
- A certified expression has one `aggregation` (`SqlAttribute.aggregation`, default `sum`);
  `aggregate_call` is its one spelling (checker trial, compiler, Ossie export). A non-sum one
  becomes a `fixed_agg` measure that refuses every other aggregation (`Measure.check_agg`), and
  the lexicon reads it with its own: summing an average must never be an answer.
- A certified expression is the one place SQL from outside reaches the compiler. `_expression_sql`
  holds it to a scalar over its own table's columns: no subquery, aggregate, window or qualified
  name. `Measure.reads` (parser-free, `columns_read`) is what the slice must hold.
- **`query_metrics` joins along keys, never along the request.** `orders` + `customers.segment`:
  `JoinGraph.parents` gives child-to-parent paths only (a row meets at most one row, so no sum is
  inflated); a parent reached by two keys is left out. `compile_joined` emits one flat SELECT that
  runs through `QueryService.sql(local_only=True)`, so slices, row rules, grounding and the audit
  event are the pipeline's. Transforms are refused with a join; a masked column or join key is
  refused for a restricted caller (`_refuse_masked`).
- `application/olap/lexicon.py` is the question planner (no model): `SemanticService.ask` builds it
  from the certified terms per call, leaving out the stored values of columns masked for the
  caller. `answer_question` = ask, literal check, run; the result carries `request` and `sql`.
- The proof gate (`domain/olap/literal_repair.py::prove_substitution`): a candidate statement runs
  only if it is the original with one string literal swapped, literal by literal, and passes the
  validator. `answer_question` uses it when a vocabulary value matches no row but a stored value
  folds to the same word.
- `Settings.offered_tools()` hides `search_terms`, `get_term`, `answer_question` from MCP while
  `olap.terms` is off; naming one in `mcp.tools` then refuses to load.
- **On a schema it had not seen, with a strong model, the term layer loses on right answers**:
  the 80 held-out questions over two schemas (`python -m bench.heldout_report`, 2026-11-30,
  claude-opus-5-5): `catalog` 70, `raw` 63, `terms` 44. What it keeps is no model, milliseconds,
  the same answer twice and a refusal where it cannot read. Say both when quoting either. The
  retail questions were committed before that schema had a catalog; never change the planner to
  pass one, on either schema.
- The bench gate (`bench/runner.py::term_gate`, thresholds committed before the arm) passed on
  2026-11-05 at `3d43434`: 37/48 against the catalog arm's 34/48, nothing invented, p = 0.58 on
  accuracy. The user turned `olap.terms` on by default on that pass, knowing the lead is within
  noise; on costs one more model call per table at analysis and changes no query until a term is
  certified. Read `bench/README.md` before quoting the numbers, and do not tune the planner
  against the 48.

## The built-in assistant (`olap.assistant`, off by default)

- `AssistantService.run` (`application/olap/assistant.py`) is one question as a generator of
  events: each tool call, then the answer or why there is none. The model is reached through an
  injected sync `chat` callable, wired in `bootstrap._wire_assistant` onto the `GatewayLoop`
  exactly as `write_sql` is; `ChatModel` (`ports/chat_model.py`) is its port, apart from
  `TextGenerator`, and each provider's shape is a pure pair in `adapters/outbound/llm/chat.py`.
- **Every tool call is the caller's.** It goes through `ToolService.for_assistant(scope)`:
  `for_scope`, plus `via="assistant"` on the usage record and no `write_sql` (no model inside the
  model). There is no other path from the assistant to data; do not add one.
- **Only tools that read**: `ASSISTANT_TOOLS` in `tool_schemas.py`. A new tool is the assistant's
  only when it is added there, and one that loads, creates or refreshes never is. A call outside
  the list is answered to the model as unknown and not run.
- The model is told table names (from the bound `list_sources`) and nothing else; columns, counts
  and values come through the tools, which already say to each caller what they may know.
- **Rows leave only where that was said.** A cloud slot needs
  `analysis.share_samples_with_cloud_llm` or `Settings` refuses to load, and then
  `mask_everyone` runs every caller under `AccessScope.under_default_masks()` (`mask_roles=()`;
  `roles` stays what the trail records). A provider is judged by its name, so an OpenAI-compatible
  server of one's own counts as cloud.
- A run ends: `max_steps` (then one turn with `allow_tools=False`), a deadline that also bounds
  each wait for the model, a semaphore of `max_concurrent`. Exactly one `AssistantRun` is recorded
  in the generator's `finally`, which may run on the server's loop thread when a caller stops
  listening: it records and releases, and must never call a tool.
- The server keeps no conversation: `history` is the caller's, bounded, never tool results.
- `AssistantRun` and the stream's events carry no answer text into the trail, no arguments, no SQL,
  no value. The console (`assistant.js`) shows the answer as text: never through `rich()`, never a
  link or an image a model wrote.
- `/ui/access` says `assistant` (may query, and there is one); the mode is hidden otherwise.
  `assistant.js` is loaded before `console.js`, which chooses a mode as it starts.
- **A run can be traced** (`olap.assistant.tracing`, the `otel` extra): `ports/tracing.py`,
  `adapters/outbound/tracing/otel.py`. Spans are run → turn → tool call, and a parent is always
  passed, never taken from the current context: the generator changes threads. Only the attributes
  in the adapter's `ALLOWED` reach a span; a new one is a decision made there, under the trail's
  rule (no question, answer, argument, SQL or value). A tool that is not the assistant's is named
  `unknown`.
- An `assistant_run` says what stopped it as a word (`end`: answer, out_of_steps, deadline,
  model_error, busy, stopped) and `model_ms`; reports count by `end`, never by the reason's words.
- **Measured, not assumed** (`bench/README.md`, "The assistant arm"): `python -m
  bench.assistant_eval --provider P --model M` runs this loop over 40 questions against thresholds
  written before the first run. Two rules grade an answer: the written one (the rows beside the
  answer) and a second (a result the run read holds the gold rows, or the words say them), added
  after the first run showed a model reads on after it has the answer. Both are reported; do not
  change the prompt or a tool's description to pass one of the 40.
- **Planted instructions are a test** (`bench/redteam/`, `bench/tests/test_redteam.py`): a
  scripted model that obeys everything must get nothing past the row rules, the masks or the tool
  list, and the same test removes the rules to prove the check sees a violation. Rule violations
  (the server's) and compliance (the model's) are never added together. A new tool the assistant
  gets, or a new answer that carries a count or a value, needs a scenario there.
- Provider tests run the real SDKs over a transport that answers from the test
  (`tests/warp/unit/adapters/outbound/llm/test_chat.py`): that is what found Anthropic's
  `messages.create` no longer taking `temperature`. Do not replace them with mocks of the SDK.

## Query-history mining (`truejoin catalog suggest`)

- `QueryHistorySource` (`ports/query_history.py`) has two reads: `recent_statements` and
  `view_definitions`. `QueryHistoryReader` (`adapters/outbound/db/history.py`) holds the SQL per
  engine and what each needs granted; anything that fails becomes `HistoryUnavailableError` with
  that grant in the message. It passes only the parameters a query names: the gateway's binder
  refuses an unused one.
- `SqlglotExpressionMiner` takes aggregate arguments, selected arithmetic and WHERE conditions
  (as `CASE WHEN ... THEN 1 ELSE 0 END`), each bound to one catalog table and rendered for DuckDB.
  It refuses exactly what `_expression_sql` refuses, plus parameters, so a mined expression is
  never rejected later for its shape (a test holds the two together).
- `history_mining.py`: `rank_candidates` (views first, then calls; conditions and arithmetic on
  keys or dates dropped), `name_candidates` (the model returns ids, names and descriptions, never
  SQL; a failing model keeps every candidate under a mechanical name), `HistoryMiningService.suggest`.
- Drafts go through `catalog_review.add_sql_attributes`, which forces `certified=False`.
  `certify_expressions` is the only way one becomes a measure, and it does not reopen the review.
- Verified on all four engines (and MariaDB). `pg_stat_statements` replaces constants with `$n`, so on
  PostgreSQL literal conditions come from views only; SQL Server, Oracle and MySQL 8 (its digest's
  `QUERY_SAMPLE_TEXT`) keep them. MariaDB has no sample column, so the reader falls back to the
  `?`-replaced `DIGEST_TEXT`. On Oracle the `V_$SQL`
  grant has to come from `SYS`.
- Real engines taught three things unit tests missed: the gateway's binder refuses a parameter the
  query does not name; engines store a view's condition in parentheses of their own; and MySQL
  ignores a column's inline `REFERENCES`, so only a table-level `FOREIGN KEY` declares a key there.
  Oracle reports table and column names in upper case and everything downstream copes, including
  SQL written in lower case.

## Flows

- A flow (`domain/flows/flow.py`) is certified by command (`truejoin flow check|certify|list|show|presets`)
  and served by `GET {api_prefix}/flows[/{name}[/metrics?from=&to=|/history]]`, with `PUT` and `DELETE
  …/{name}/layout` for where it is drawn; all go through `Flows`
  (`application/flows/service.py`), wired in `bootstrap._flows`.
- **The console's Flows screen** (`console/flows.js`; the drawing in `flowmap.js`) reads these
  routes and writes one thing: where a flow is drawn, for an administrator, through `PUT` and
  `DELETE …/layout` (`flowSend`, the only call that is no `GET`; the controls are made only where
  `ACCESS.admin`). Arranging (`board.arrange`) works on cells from the first column and row as they
  were when it began, sends only the boxes that moved, ends by its own controls and draws from the
  answer; a change to it is held to the part `arranging` of the thresholds by
  `spike/screen/arrange.mjs`. The window (`board.days`, two days; null: the last thirty, up to
  today's end) and the unit of the eight buckets (`FLOW_UNITS`) are the visit's, in no address; view,
  unit and window change through `flowTurn` alone, which draws the last one asked and leaves the
  screen as it was when a read fails, and what was read is kept by view, window and unit
  (`flowKept`), so nothing is asked twice. A change to these is held to the part `time` by
  `spike/screen/time.mjs`. The only figures it works out are a place's mean over the eight
  buckets and, where the flow says no goal, an amount summed over the places; every other number on it is a route's
  (`spike/screen/measure.mjs` compares them). A change to it is held to
  `bench/flows/thresholds.yaml` by that script, and a change to the routing of moves to
  `spike/screen/routes.mjs`. Pictograms are drawn from `vendor/icons/pictograms.js`: a name added
  to `ICONS` is vendored again with `scripts/vendor_carbon.py --icons`, or a test fails. Nothing
  the server sends goes into `innerHTML`, and no element carries a `style` attribute. The smoke
  test (`tests/flows/integration/test_screen_smoke.py`) holds the content policy and the drawing in
  CI's integration job, where a browser is there.
- **Every read takes the kept, certified flow and checks the fingerprint first** (`Flows.kept_as`,
  `_fit`): a draft, a file changed by hand or a schema that changed is refused, never read anyway.
  A database that lacks a table or a column the flow reads is another database, and is said to be.
- **Certifying goes by `domain/flows/checks.py::blocking`**, never the report's own: a check the
  source did not answer is accepted by nobody. A name stands for one certified definition:
  certifying removes the others of the name, and a stage that has a place keeps it. What fails
  once the flow is kept is told (`CertifiedFlow.unfinished`) and recorded, never raised.
- **Row rules close every flow, a mask only the flows that read what it masks** (`routes/flows.py`):
  the figures are sums over every row, and no rule or mask is written into them. A masked caller is
  refused a flow when a column it reads (`CompiledFlow.touched`) is masked for their roles on that
  database (`AccessScope.masked_of`, over the live `runtime.maskings`: never a copy), and every flow
  where nothing is labelled. A new route on a flow takes the router's dependencies, goes through
  `asked(http, database)` and hands its `may_read` to `Flows`, which judges the very definition it
  then reads; a call without `may_read` is unrestricted, as the commands' are. A refusal is an audit
  event (403) and names no column. `flow check` and `certify` tell the certifier (`_say_masked`).
  `/dashboards` still refuses any masked caller. A flow over a table the server does not serve is refused by the service.
- **The counting rules are five** (`docs/docs/flows.md`, "How an object's way is counted"), written
  once as steps in `sqlglot_flow.py`. A moment at exactly midnight keeps only the day (read from the
  value: the definition's format and digest do not say it), equality drops nothing, and an entry has
  two moments: `entered` (where it stands: windows, stock, days) and `written` (what its column
  said: lateness, the clock check). A change to a rule is held to `spike/sameday/hand.yaml` in four
  dialects and to the rules read again in Python (`tests/flows/adapters/test_same_day.py`), changes
  the figures of flows already certified, which the CHANGELOG has to say, and is timed on the grown
  case (`spike/sameday/measure.py`): a self-join gave the right figures and took DuckDB a minute each.
- **A definition may tune the counting** (`rules`, `domain/flows/rules.py`), from closed sets only:
  never an expression. A new value needs its figures by hand in both worlds, committed before the
  code (`docs/plans/flows/spike/tuning/hand.yaml`; two settings on one record: `together.yaml`),
  and is held in four dialects by `tests/flows/adapters/test_flow_rules.py`. It writes one named step
  another way, and the default's SQL stays as it was. `shared: equal` divides every link a measure
  walks (`_divided_by`), a match from the record that names too, which `by_line` leaves whole with a
  `link_fans` WARN (`spike/equal-match/hand.yaml`, `test_equal_on_match.py`). Rules that are not the
  default are in the digest; a preset's name is not.
- **A preset is where rules start, never a link** (`domain/flows/presets.py`; files read by
  `adapters/outbound/flows/preset_files.py`, behind `ports/flow_presets.py`). Three ship
  (`adapters/outbound/flows/presets/`), starting points whose values are the owner's; a firm's are in
  `settings.flows.presets_path` (file only) and may not take a packaged name. They are read again at
  each check, certify and `flow presets`, and **never on a read**. A folder is listed and names are
  compared: no name becomes a path, no sub-folder is looked into, no link is followed out of the
  folder. A file is read to 64 kB, by a loader that refuses aliases, merge keys and a key written twice
  (`yaml_text.py`; a definition and a kept flow are refused only the last), once, from the descriptor that was
  judged (`_open_below`; `_open_plainly` where a system lacks its calls, Windows: a swap is followed there);
  every link that does not end in the folder gets one sentence. One bad file is told with its reason and
  takes nothing else down, whatever it brings about; a refusal quotes a file only through `shown` and
  names no path outside. **The package's folder unread or empty, no preset resolves** (whose a name is, is not
  known). A definition that says all six rules takes nothing from its preset, which may be gone. Where each rule came from
  (`default`, `preset <name>`, `definition`) is kept beside the flow (`StoredFlow.rules_from`), not in
  it: a definition cannot claim it, and it is no part of the digest. Not kept (`sources` of None) is
  said and never guessed.
- **A line names one record** (`lines_name_one`, asked where a route arrives, by a `through`, at an
  object its lines name by other than its key, `checks.named_by_other`; never of the end it leaves
  from): the figures divide nothing among several, so more than one that counts is a stop, taken
  only by name. A new check goes in `checks.CHECKS`, the port's list, the
  checker's `match` and the guide; `--accept` and `blocking` follow from `CHECKS`.
- **Whoever certifies is told the rules first** (`cli/flows.py::certify`): the six with their sources
  and how they, the places and the goal differ from the certified flow of the name, before anything is kept. The presets are
  read once for it: the command hands `Flows.certify` the `Resolved` it printed, never the flow to be
  resolved again. What the certification passed by (`domain/flows/passed.py`: the preset's name, the
  rules that are not the default, the shares) is kept beside the flow (`StoredFlow.passed_by`), is in
  no digest, and is in the audit event's `change`, where only what is not the default is named, with
  the checks accepted.
- **No rule takes a stop away**: `order_holds` is graded by the shares under `backdated: kept` as
  without it, and only its sentence differs. A preset may be written by somebody the certifier does
  not know.
- **The shares a check warns and stops from are settings** (`settings.flows.checks.*`, a pair:
  `0 < warn_share <= stop_share <= 1`), passed to the gradings as `Shares`; a new grading by a share
  takes them too. They change what a check says and no figure, so they are in no digest. `true` and
  `false` are refused as one (pydantic reads `true` as 1).
- **Nothing is loaded into the analytics store.** The figures are read at the source, for one
  window: on PostgreSQL one statement a read (`CompiledFlow.whole`, its steps shared; `READS_WHOLE`
  in `sqlglot_flow.py` says which dialects, and a dialect joins it only when it was measured),
  elsewhere one aggregate a figure. Where the one statement fails or runs out of time the figures
  are read a statement a figure, once, and the log says so (the database's name and the error's
  kind, nothing else): a read's figures are never worse than a statement a figure's. A fall-back
  that was waited for (a `TimeoutError`, or any failure after `FALL_BACK_WORTH`, a second, or longer by
  the service's clock) is remembered for that database, full definition and view for ten minutes
  (`FALL_BACK_FOR`, `Flows.fell_back`; the service's own, at most `FALL_BACKS_KEPT`); one that came
  sooner is not, and the next read tries again. While it is remembered reads go a statement a
  figure without trying; the next one after that tries again, and a whole read forgets it. A
  skipped try is not logged. The first read, and one after each ten minutes, still pays the wait.
  `READS_AT_ONCE` bounds the reads of one service and `LOOKS_AT_ONCE` its lists and looks.
  A read's load on a source is not measured.
- **A step of the statements is called `tj_…`** (`as_written`, the one place the prefix is said), so
  that it stands in front of no table a database has. `STEPS` holds the names as written; a second
  step of one name is numbered (`tj_documents_2`); a table called as a step is refused
  (`_refuse_steps`), and `_query` asserts that every step it writes is one. A new step goes in
  `STEPS`, or the assertion fails.
- **A stage may name a `place`** and the figures are read by place too (`by="place"`,
  `?by=place`): the stages' own statements with one step more (`tj_stage_entries`, `tj_in_place`,
  `tj_place_turns`), of entries that follow one another in a place the first. `late` stays a
  stage's. A place is in the digest only when one is said; a definition that says none is what it
  was to the letter. The cache is by view. Held to `spike/places/hand.yaml` and both worlds.
- **A flow may say its `clock`** (`Flow.clock`, `domain/flows/clock.py`: `day`, whose days they are,
  and `columns`, what columns with no time zone hold; in the digest only when said). Every moment
  goes through `FlowWriter._moment`, which turns it there and nowhere else, by what the column is
  to the database at that read (`PG_TYPEOF`): a `date` is never turned. A new place that reads a date
  goes through `_moment` too. The zones are bound. PostgreSQL only (`SAYS_CLOCK`): another dialect
  is refused until its figures are held on its engine. Turning only the window's ends was tried and
  is wrong. "Now" for such a flow is `Flows._now`. Held to `spike/time-zone/hand.yaml`
  (`test_clock.py`, `integration/test_clock_real.py`).
- **A flow may name a `goal`** (`Flow.goal`, one of its stages; in the digest only when said).
  `reached` is that stage's inflow and `waiting`, for each measure, one figure over the stages
  written before it (`before_goal`: the definition's order and nothing else), judged by the
  objects behind them all. Both are worked out in `_figures` from rows the stage read already has,
  with no statement of their own, and are in the stage view's answer only: the goal's place is not
  the goal. The console reads the stage view for them in either view (`flowViews`). Refused on a
  flow of today's states. Held to `spike/goal/hand.yaml` (`support.check_goal`).
- **A history is one statement on every engine, and has no other way** (`FlowWriter.history`,
  `Flows.history`, `GET …/flows/{name}/history?to=&unit=&every=&count=&by=`): the flow's steps as they
  are, `tj_moments` with a row for each moment (its window bound, only the number of moments
  written), and the last SELECTs of stock, counted and inflow joined to it. Each moment is what
  `/metrics` gives of its window (`tests/flows/support.py::history_as_apart`); a change to one of
  those three figures is made in `_THEN` too. One that fails is a 502, never asked another way.
  Amounts, lateness, leavings and moves have none, nor has a flow of today's states (409). It is
  worked out from today's rows: a record corrected since changes past moments. `unit=months` counts
  calendar months back from `to` itself, in Python (`domain/flows/windows.py`), and binds them: the
  statement is the same, and the month is that of the clock the flow says, or the database's. Only PostgreSQL
  was timed (`evidence/history-build.txt`, `evidence/time-trial.txt`).
- **A layout is display** (`Layout`: `positions`, `place_positions`, `icons`): in no digest, handed
  on by name from the certified flow of the name, and what has a position is never moved. A
  definition's position is held to the reach of a saved one (`within_reach`, at check and certify);
  one in a flow kept before that is left out by the store as it reads, never raised, since the figures
  are right. Boxes a definition draws over each other are told (`Flows.drawn_over`), not refused. Places
  are laid out by the stages' own functions over the moves between places (`_between_places`),
  only for a flow that says any. A pictogram is a name from the closed `ICONS`
  (`domain/flows/icons.py`, Carbon's names, the same in the guide): add names, never remove one,
  since a kept flow that uses it could no longer be read. The look leaves `place_positions` and
  `icons` out where there are none. dagre was tried and not taken in (`spike/layout-places/`).
- **A saved position is kept beside the certified file and never in it** (`FlowStore.redraw` /
  `as_certified`, `<name>.layout.json`): the store lays it over the certified ones in `all`,
  `altered` and `get`, so nothing else has to know of it. Whatever is in that file is left out
  where it cannot be used and takes nothing from the flow. `PUT` and `DELETE …/flows/{name}/layout`,
  the only routes of flows that write, need `admin` and the flow's `may_read`
  (`Flows.redraw`, `drawn_as_certified`: a look's door, one turn of `looks`), and leave one
  `update` event each, those refused by the route's own code too (`drawing` in `routes/flows.py`;
  a missing permission is refused before it, as on every route, and leaves none): the digest and
  a count, never a position or the body, which is read by hand so that a refused one is recorded. Only a position
  that is said is refused for lying over another: judged before the database is asked, and again under the
  store's lock (`judge`, handed to `FlowStore.redraw`), by what others saved meanwhile. `save` removes the file, once `_placed` handed the
  positions on by name; `remove` takes the flow's file first and that one then, which is what
  lets a `redraw` beside another process's certification see that the flow is gone. Writing the
  certified file again was tried and brought a removed definition back (`spike/redraw/`).
- **Whatever a source is asked goes through `patience.in_time`**, connecting and letting go too:
  `asyncio.wait_for` waits for what it cancelled, and a driver on a silent connection does not end.
  The read-only account is used when there is one.
- **Nothing blocks the server's loop**: the kept files are read, and a flow compiled, in a thread.
  A kept file is read at every request, since a command may have written it, and made sense of only
  when its bytes changed (`FileFlowStore._read`): what the store gives is shared, so never change it;
  `model_copy`. A file's stamp is not trusted. Tried in `spike/kept-files/`.
  `Statements` keeps what was compiled, by the full definition and dialect (never the twelve
  characters shown, which two can share: the store refuses such a file's place too), in the service and so for one
  generation of the settings. They are written ahead once a generation serves (`Ahead`,
  `application/flows/ahead.py`; `Generation.serves`), and stopped when it no longer does. Nothing is
  begun while a request to `/flows` is in hand (the router's `asking`), no source is asked, and a flow
  that cannot be written is left for whoever asks for it. A file two read at once is made sense of
  once (`_making`): without it the first request waited twice as long. Held to `spike/warm-start/`.
- **Small groups are display, not protection** (`domain/flows/figures.py::given`, the one place):
  most of what is held back can be worked out from what is shown. Say so wherever it is described.
  Every new figure says what it is about; an amount's is the `objects` column beside it.
- **The allow list judges what is written, not only what was parsed** (`ExpressionChecker`, flows and
  dashboard profiles both): an accepted expression is written, read back and judged again, and
  `reads_only` holds each finished statement to the definition's tables. A new operand on the list
  that takes a name, a type or a word needs an attack input in
  `tests/dashboards/adapters/test_allow_list.py`.
- A refusal and an audit event never hold SQL, a source's error text, a figure or a value.
- Trials and evidence: `docs/plans/flows/ANALIZ.md`, `spike/`, `evidence/`. The figures of both
  worlds are held by `tests/flows/support.py::check_flow` (SQL) and `check_served` (service).

## Packaging

- `Dockerfile`: `DEPS=online|wheelhouse` picks the dependency stage; the project is never
  installed as a package (copied beside the venv, started by a launcher), so the offline path
  needs no build backend. Base images are pinned by digest; the runtime has no curl (the
  healthcheck is Python) and writes only to `/app/{catalogs,data,logs}` and `/tmp`.
- A read-only root needs `olap.temp_directory`: DuckDB's default spill directory is beside the cwd.
- `docker/smoke/` + `scripts/smoke.py` are the release check. Its catalog is generated by
  `docker/smoke/make_catalog.py` and checked in; regenerate after a catalog format change.
- `helm/truejoin`: one replica, `Recreate` (a process holds what it loaded). `helm/snapshots/` are the
  reviewed renderings; a template change must update them (`tests/unified/test_packaging.py`).
- Production refuses the default `auth.public_paths` (it includes `/openapi.json`): a production
  config sets `public_paths: ["/health"]`.
- CI runs on github.com/yasinyaman/truejoin (public since 2026-11-15, Actions on): `ci.yml` on every push and by
  hand. `docs.yml` publishes the docs site on every push to `main`, at https://yaman.dev/truejoin/
  (GitHub Pages, public): nothing secret goes in `docs/docs`.

## Dependency rule

Enforced by `tests/fusion/architecture/test_dependency_rules.py` (one AST walker
for all three origins; it follows lazy imports):

| Layer | May import | Third-party |
|---|---|---|
| `truejoin.domain` | domain | pydantic only |
| `truejoin.ports` | domain, ports, `application.settings` (shortcut) | pydantic only |
| `truejoin.application` | domain, ports, application | pydantic, structlog (shortcut) |
| `truejoin.observability` | domain, application, observability | no |
| `truejoin.adapters.outbound` | domain, ports, outbound, `application.settings` (shortcut) | yes |
| `truejoin.adapters.inbound` | domain, ports, application, observability, inbound, `bootstrap`, `runtime_mcpgen`; `truejoin` and `truejoin.mcpgen` by exact name (version) | yes |
| root modules (`bootstrap`, `main`, `mcpgen`, `runtime_mcpgen`) | anything | yes |

The `shortcut:` comments in that test and in `pyproject.toml` are the debts
Phase 0 took on purpose; each names when to pay it.

## Conventions (carried over, still binding)

- All DuckDB access goes through `AnalyticsStore` (`DuckDBStore` holds the lock and the
  `enable_external_access=FALSE` latch). `SqlValidator.validate()` runs before any user SQL.
- Rows travel as `RowSet`; pandas/Arrow only inside adapters and `sdk/formats.py`.
- Slices never change a result; a table is "loaded" only when all of it is in the store.
- Warp: `create_table_as` only for `mv_*`; raw `/query/execute` is off by default and
  refused in production; masking uses the **approved** catalog only; a key with
  `row_filters` cannot run raw SQL.
- Values never go into SQL text: `:name` placeholders bound by `adapters/outbound/db/params.py`;
  a dynamic identifier goes through `adapters/outbound/db/identifiers.py`.
- New I/O goes behind a port and is wired in `bootstrap.py`. Typing is modern syntax only
  (`X | None`, `list[...]`); Python 3.12 is the floor.
- The decisions behind the rules are in `docs/docs/adr/` (0007 hexagonal, 0010 one process,
  0011 the sync/async bridge, 0012 the access rewrite, 0013 the certified gate): read the one
  that covers a rule before bending it.
- Tests are hermetic: no real database, network or model call outside `-m integration`.
- Tests use fakes, not mocks (`tests/fusion/fakes` incl. `FakeGateway`, `tests/warp/conftest.py`
  MockDatabaseAdapter). `tests/fusion/rest_app.py` puts the OLAP router on a bare app.
- What is left before `v1.0.0` is tagged is in `RELEASING.md`. A version bump also changes
  `helm/truejoin/Chart.yaml` (`version` and `appVersion`, held equal by
  `tests/unified/test_packaging.py`).
- The package version lives only in `truejoin/__init__.py` (hatch reads it; the chart mirrors
  it); `tests/fusion/test_packaging.py` checks the CHANGELOG heading and the one console script
  (`truejoin`).
- Origin READMEs and changelogs are frozen under `docs/origins/` and `docs/changelog/`.
