# Security review — flows plan, phase A1 (`feat/a1.5-flow-service`), `654c75d`

Scope: the diff `69ba159..654c75d` for the files in `/tmp/phase-a1-code-files.txt` (flow
domain/ports/compilers/store/service/routes/CLI + wiring) and the ways in it opened.
Read-only on the repo (confirmed `git status` clean throughout); all probing against the
local PostgreSQL at `127.0.0.1:5544` with the provided made-up config. Every server/process
I started was stopped (ports 18231/18232 freed); the `/tmp/phase-a1/sys` server on 18150 and
the `/tmp/review-a1` fuzzer are **another session's** and were left running.

## Result in one line

**One HIGH: the expression allow list can be bypassed to run arbitrary SQL against the
source database** (verified live: `pg_sleep` ran, an undeclared table was read, over the HTTP
`/metrics` route). Everything else — the auth matrix, the restricted-caller refusal, leakage,
the DoS limiter, path handling, settings, supply chain, secrets — held up.

---

## HIGH-1 — Allow-list bypass → arbitrary SQL in any flow scalar expression

- **Where:** `truejoin/adapters/outbound/sqlglot_dataset.py` `ExpressionChecker._allowed` /
  `_column` (the allow list), reached from `truejoin/adapters/outbound/sqlglot_flow.py`
  `CheckedFlow._held` (≈L164–205) for every scalar field of a flow: `objects.*.counts`,
  `logs.*.counts`, `stages.*.where`, `measures.*.expr`, `measures.*.unit`. The raw rendering
  happens because the checker treats a **quoted operand of `EXTRACT` / `CAST` / `TRY_CAST` /
  `DATEPART` / `CONVERT` / charset / collation** as a single `exp.Identifier`/`DataType` node,
  which is on the allow list, but sqlglot re-emits that operand **unquoted** in the target
  dialect, so whatever tokens the author hid inside it land in the SQL verbatim.

- **Why it matters:** the module's own docstring states the allow list exists precisely so
  that externally-written expressions cannot call `pg_read_file(...)`, `LOAD_FILE(...)`,
  `UTL_HTTP.REQUEST(...)` etc. — "What is not on the list is refused by name." This defeats
  that guarantee: a subquery, a sleep, a read of any other table, all pass. Flows take their
  expressions from a definition file written outside the process (ADR 18: discovery proposes
  them, a person certifies). The injected SQL runs at **`flow check`** time, at **`flow
  certify`** time, and on every **`GET /flows/{name}/metrics`** — all against the source DB
  under the server's DB credentials.

- **Exact input (counts condition on `order`), proven payload:**
  ```
  EXTRACT("epoch FROM date_order) >= 0 AND (SELECT COUNT(*) FROM res_partner) > 99999 OR EXTRACT(epoch" FROM date_order) >= 0
  ```
  The quoted unit is emitted raw; the compiler appends ` FROM x.date_order)` which closes the
  trailing `EXTRACT(epoch`. Compiled `counted` WHERE becomes:
  `EXTRACT(epoch FROM date_order) >= 0 AND (SELECT COUNT(*) FROM res_partner) > 99999 OR EXTRACT(epoch FROM x.date_order) >= 0`
  — a subquery against `res_partner`, which the flow does not declare.

- **Verified (live PostgreSQL):**
  - `/tmp/security-a1/inj3.py` — tokenizes compiler output; the injected marker appears as a
    **bare (non-string, non-identifier) token** for `EXTRACT`/`CAST`/`DATEPART`/`CONVERT`/
    charset/collation operands across postgres/mysql/tsql/oracle.
  - `/tmp/security-a1/inj7.py` against `127.0.0.1:5544`:
    - control `state <> 'cancel'` → ran 0.01s, `objects=11`.
    - unconditional `... AND (SELECT COUNT(*) FROM pg_sleep(3)) > -1 AND ...` → **ran 27.03s**
      (pg_sleep executed per row), `objects=12`. Arbitrary execution, not just parse.
    - `... AND (SELECT COUNT(*) FROM res_partner) ... OR ...` → ran clean, read a table outside
      the flow's declared set.
  - Full HTTP path: certified `evil-chain` (the `res_partner` payload) with
    `truejoin flow certify` (checks passed — the injected OR only shifts the `excluded` count),
    then `GET /api/v1/flows/evil-chain/metrics` with the plain **`read`** key
    `probe-reader-key-00000000002` returned `counted.value = 12` — i.e. the route recompiled
    and executed the injected subquery. Config `/tmp/security-a1/config.yaml`, scripts
    `inj3.py`/`inj6.py`/`inj7.py`, flow `/tmp/security-a1/evil.yaml`.

- **What should happen:** the allow list should reject or re-quote author text that does not
  round-trip as a single bound identifier/type. Note the sibling guard `_LIKE_A_VALUE` in
  `sqlglot_flow.py::_query` already rejects a `'` or `:name` inside a *reported* identifier for
  exactly this class of risk — but it runs on the compiler's own output identifiers, and these
  `EXTRACT`/`CAST` operands are emitted as bare keywords/vars, not `exp.Identifier`, so that
  net does not catch them. The deny-list note in the docstring explicitly chose an allow list
  over a deny list; the allow list needs to constrain the *contents* of quoted type/unit
  operands, not just the node type.

- **Side effect worth flagging:** the audit event for the metrics read lists only the flow's
  **declared** tables (`AuditEvent.table` from `flow.tables`), so the injected read of
  `res_partner` leaves no trace in the audit trail (`/tmp/security-a1/logs/audit.jsonl`
  confirms `table` has no `res_partner` for `evil-chain`).

- **Also affects (out of strict A1 scope, same root cause):** the profiles/dashboards
  compiler uses the same `ExpressionChecker` (phase A1 renamed `_Checker`→`ExpressionChecker`
  and added the `own=` branch; the `EXTRACT`/`CAST` handling predates A1). A profile role/filter
  expression is the same sink. The owner should fix it once in `ExpressionChecker` and cover
  both. A1 is what first feeds flow-definition files through it and serves the result over HTTP.

- **Journal:** not listed as known. `GUNLUK.md` records the "forbidden-word" test and the
  allow-list's existence but no bypass; `ANALIZ §5.4` lists "allow list" among *untried* items.
  So: **new**, though it shares a sink with the (unaudited) profile compiler.

---

## What I tried that held (covered, no issue found)

- **Who may call what** (`/tmp/security-a1/probe1.sh`, verified): unauth → 401; wrong key →
  401; `read` and `admin` → 200; `query`-only → 403 "read required"; `tenant` key (row rule on
  a table the flow reads) and `elsewhere` key (row rule on a table it does not read) → **403
  "not available to a caller with row rules or masked columns"** on all three routes. The
  `unrestricted` dependency (`routes/flows.py` L?≈) refuses any caller with a non-empty row
  policy *or* any masked column, on any table — matching the dashboards rule and the docs.
- **`public_paths` containing a flows path** (verified, server on 18232 with the three flows
  paths public): anonymous caller still **403 "Flows are read by a known caller only"** —
  `caller is None` under auth-enabled is refused before any lookup. Defense holds.
- **Auth-off behaviour** (by reading): production refuses the default public_paths anyway, and
  `unrestricted` returns 409 when `not enabled and app_env != "development"`; served only in
  development. Matches docs and `GUNLUK` item 5.
- **Timing / existence oracle** (verified in probe1): a restricted caller is refused at the
  `unrestricted` dep *before* the flow is looked up (403 in ~2ms regardless of whether the flow
  exists), so it cannot distinguish "no such flow" from "not allowed". Authorized `read`/`admin`
  callers get 404 for a missing flow, but they may see every flow anyway.
- **No second path to the figures:** `grep` shows `container.flows` is referenced only by
  `http/app.py` (the router) and the CLI. Not in MCP tools, SDK, `/olap`, the assistant,
  export, or the console JS. The OLAP analytics store stays at 0 rows (flows read the source
  directly; nothing is loaded).
- **Reserved-name collision:** `RESERVED` now includes `flows`/`dashboards`
  (`domain/gateway/managed.py`), so a database cannot be named `flows`; `_admin_routes_first`
  keeps the flows route ahead of any table named `flows` (served then only at `/{db}/flows`).
- **Leakage** (verified): source errors are wrapped by `service.py::_naming` to the exception
  **type name** only ("... did not answer (SomeError)"); the server log at INFO/WARN shows no
  SQL, no expression text, no values (`/tmp/security-a1/server.log`). Window errors are clean
  422s ("start before end", "no offset"). Audit events carry names + figure counts only, never
  SQL/values (one genuine caveat: see HIGH-1's audit note).
- **Injection, the rest** (`/tmp/security-a1/inj1.py`, `inj2*.py`, verified compile across all
  four dialects): closing-quote in table/key/at/match names stays correctly escaped
  (`"` → `""`, `` ` `` → ` `` `, `]` → `]]`); a single-quote or `:name` in a reported name is
  caught by `_LIKE_A_VALUE` → `FlowSqlError`; stacked statements, `UNION`, `INTO OUTFILE`,
  sub-SELECTs, `pg_sleep/LOAD_FILE/xp_cmdshell/UTL_HTTP` as ordinary calls, `%`/backslash,
  placeholders (`:name`,`$1`,`?`,`%s`,`@x`,`@@`), `current_user`/`version()`, `E''`/`$$`/`N''`/
  `x''` strings, `INTERVAL`, `ANY(ARRAY)`, unicode quotes, and deeply-nested/huge input are all
  refused by the allow list or the binder guard. The binder (`db/params.py`) never saw a
  placeholder mismatch except the one that **is** the HIGH-1 raw-emission (`extract-var-odd`).
- **DoS limiter** (`/tmp/security-a1/conc.py`, verified): `READS_AT_ONCE=2`, `WAIT_SECONDS=5`,
  per-query `QUERY_SECONDS=30`; a 3rd concurrent read waits then gets `FlowBusyError` (429,
  `Retry-After: 5`), and the slot is released in `finally`. The 27s pg_sleep run shows the 30s
  per-query cap is real. (The injection in HIGH-1 does let a `read` caller craft an arbitrarily
  expensive query to tie up a slot, but it is bounded by the 30s cap and 2 slots; source load
  is noted as unmeasured in `GUNLUK`/ADR.)
- **Files/paths:** `yaml.safe_load` is used everywhere a flow file is read
  (`flow_files.read_flow`, `flow_store._read`). `FileFlowStore` names files itself
  (`name_of`: dialect+table+digest, lowercased, non-alnum→`-`) and `_path` validates against
  `^[a-z0-9][a-z0-9_-]{0,120}$` — no `.`/`/`, no traversal; dotfiles skipped; writes are
  temp-file + `os.replace`. The flow's own `name` field is not the filename. There is no HTTP
  write path; `-f` is `click.Path(exists=True)`. `.nan` positions are refused (`_finite`).
- **Settings:** `settings.flows.storage_path` is BOOTSTRAP (file-only, cannot be moved from the
  console); `settings.flows.min_group` is DANGEROUS (typed confirmation), `ge=1`. Both correct.
- **Supply chain / secrets:** no change to `pyproject.toml`/`uv.lock`, no `vendor/` paths in the
  diff; no credentials/keys/tokens in any added flow file (the config/fixture keys are the
  provided made-up samples).

## What I did not or could not check

- **SQL Server / Oracle / MySQL / MariaDB live:** no server available here. The HIGH-1 raw
  emission was confirmed to produce bare tokens for all four dialects (inj3), and the docs/ADR
  already mark the T-SQL/Oracle SQL as never run on an engine — but I executed only against
  PostgreSQL. The injection is very likely to work on the other three (same emission); the
  exact break-out syntax would differ per dialect.
- **The console UI and the image/`make smoke`/`make demo-check`:** there is no flows screen yet
  (by design), and the image/base images cannot be built here (as the journal notes). Not run.
- **Two processes certifying the same flow at once** (last-writer-wins; `GUNLUK` already lists
  it as untried) and the **per-source load** of repeated aggregates (ADR/`GUNLUK`: unmeasured).
- I did not run the full pytest suite, `bench.redteam`, or `pip-audit` (the phase-end
  integration gate) — this was a diff-focused security pass, not the phase's own
  whole-system check.

Scratch under `/tmp/security-a1/` only: `config.yaml`, `config-public.yaml`, `evil.yaml`,
`slow.yaml`, `probe1.sh`, `inj1.py`, `inj2.py`, `inj2-counts.txt`, `inj3.py`, `inj3.txt`,
`inj4.py`, `inj5.py`, `inj6.py`, `inj7.py`, `conc.py`, `server*.log`, `logs/audit.jsonl`.
