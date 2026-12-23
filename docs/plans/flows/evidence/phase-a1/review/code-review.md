# Review of phase A1 of the flows plan (`69ba159..654c75d`, at `654c75d`)

Read only: nothing in the repository was changed (`git status` is clean). Every script named below is under `/tmp/review-a1/` and runs with
`cd /home/claude/truejoin && UV_SYSTEM_CERTS=1 uv run --frozen python /tmp/review-a1/<script>`.

**Result: two important findings, six minor, three nits.** The SQL writer itself came out clean: on 600 random small worlds it gave exactly what the four counting rules give when written out in Python, and the division of a shared document did the same on 400 (details at the end). The first important finding is therefore a consequence of a rule as written, not of a mistake in writing it.

## Important

### 1. Two stages on the same day: the earlier one disappears, and a move nobody made is reported

- **Where:** `truejoin/adapters/outbound/sqlglot_flow.py:645` (`_KEPT`: `g.moment <= f.moment`); the check's words at `truejoin/domain/flows/checks.py:125-135`.
- **What goes wrong:** a dated entry is dropped when a later stage was entered *at or before* it. Columns that keep only the day make every same-day pair a tie, so the earlier stage is dropped. The customer world's own flow reads four such columns (`transaction_date`, `posting_date` are `DATE` in `tests/flows/fixtures/musteri/schema.sql`).
- **Verified on the project's own customer world** (`s7_same_day_world.py`, through `Flows.certify` and `Flows.read`, June window). I moved one invoice and its payment onto the day of their order (SO-07, INV-03, PAY-03, all 2026-06-08):

  | | dates apart | same day |
  |---|---|---|
  | inflow `ordered` | 2 | 1 |
  | inflow `invoiced` | 1 | 0 (nothing) |
  | moves | `quoted > ordered` 2, `ordered > invoiced` 1, `invoiced > paid` 2 | `quoted > ordered` 1, **`quoted > paid` 1**, `invoiced > paid` 1 |
  | median days `invoiced > paid` | 10.5 | 14.0 |

  The lead is shown going from quoted straight to paid; the order and the invoice it had that day are in no figure. It certified without a warning.
- **Verified on a minimal table** (`s1_same_day.py`, same result in all four dialects): five orders placed in June, three shipped the day they were placed. Inflow `placed` is 2 and not 5; `placed > shipped` is 1 move with a median of 5.0 days (over the four that shipped it is 0). `order_holds` reports `placed: 3 of 5 entries came after a further stage`, which is a **stop** ("stages in the wrong order") for data that is in order.
- A date-only stage after a stage with a time of day has the same effect without a tie: the date reads as midnight and so precedes the same day's timed entry.
- **Journal:** known as untried, not as wrong. A1.0 lists "aynı gün iki aşama" under "Denenmeyen durumlar", and `ANALIZ.md` §5.4 says of ties "veride yok". The rule is deliberate: §5.4 rule 3 says "aynı anda ya da daha önce", and `test_rule_3_a_date_only_moves_an_object_forward` holds it ("At the very moment it was received: the further stage has it"). Rule 4 ("on equal moments the earlier stage comes first") can therefore never apply to two dated stages. What this does on date-only columns is written nowhere.

### 2. A source that stops answering during the fingerprint holds both read slots with no deadline

- **Where:** `truejoin/application/flows/service.py:367-368` (`read`: `_fit` runs inside the turn), `:339-351`, `:194-195` (`connect`); `truejoin/application/flows/reuse.py:34,40`.
- **What goes wrong:** `QUERY_SECONDS` bounds only the figure statements (`_Asking.rows`). Before them, each read connects and reads the catalog (`profiler.tables()`, then `outline()` per table) with no `wait_for`. If the source accepts the connection and then stalls there, the read never gives up and never returns its slot. Two such reads and every later metrics request gets 429 for as long as the driver waits (asyncpg has no command timeout by default). `GET /flows` and `GET /flows/{name}` take no turn at all, so they pile up, each with a pool of its own.
- **Verified** (`s13_hang.py`): with `get_tables` never returning, `query_seconds=0.05`, both reads were still running after 1 s (20 times the bound), and a third reader got `FlowBusyError`.
- Needs a source that stalls rather than refuses (a catalog query behind a schema lock during DDL, a dropped network path). I rate it important because it is a hang; it affects the flow routes, not the rest of the server.
- **Journal:** not there. A1.5 writes "sorgu başına 30 sn" and lists only the load on the source as untried.

## Minor

### 3. Each metrics request does about 0.2 s of parsing and compiling on the server's event loop

- **Where:** `service.py:161` (`kept_as` reads and validates every kept file), `:368` → `reuse.py:31` (compile for the fingerprint), `:369` (compile again); `truejoin/adapters/outbound/flows/flow_store.py:107-119`.
- **Verified** (`s5_loop.py`, customer flow, 8 stages, one kept file): `kept_as` 26.5 ms, one compile 91.6 ms, a whole read against a source that answers at once 215 ms, which is those three added up. None of it is awaited, so REST, `/olap` and MCP on the same loop wait meanwhile. `GET /flows` compiles every kept flow of the dialect, outside the bound on reads.
- **Journal:** not there.

### 4. A stray copy in the store folder makes certify fail after it has taken effect, with no audit event

- **Where:** `service.py:263-266` (save, then remove the others of the name); `flow_store.py:51-53` (a name the store did not make is refused), `:112` (every `*.yaml` is a kept flow).
- **Verified** (`s11_copy.py`): with `supply-chain (copy).yaml` beside the kept file, certifying a changed definition raised `FlowStoreError: 'supply-chain (copy)' is not the name of a stored flow`. By then the new definition was saved and the old file removed, and it was served. The command exits 1, prints no "Certified", and `_record` is never reached, so the change of what is served leaves no audit event. Every later certify of that name fails the same way while still taking effect.
- More generally, anything that fails after `store.save` leaves a certified flow and no event.
- **Journal:** not there (A1.5 names only two processes certifying at once as untried).

### 5. One kept file with a hand-written `saved_at` takes every flow route down

- **Where:** `flow_store.py:95` and `:119` (the sort is outside the `try` that skips unreadable files).
- **Verified** (`s3_store.py`, `s12_routes.py`): with `saved_at: 2026-12-22 10:00:00` (no offset) in one of two kept files, `store.all()` raises `TypeError: can't compare offset-naive and offset-aware datetimes`. All four routes answered 500, including those of the other flow; `flow list` and `flow certify` would end in a traceback (`_run` catches `ValueError`, not `TypeError`). The port promises "one that cannot be read is skipped". The file stays certified, since `saved_at` is no part of the definition.
- **Journal:** not there. `FileProfileStore` has the same sort.

### 6. A flow certified by another OS user than the server's is certified and not served

- **Where:** `flow_store.py:68-74` (`mkstemp` makes the file `0600`, and `os.replace` keeps that).
- **Verified** (`s15_mode.py`): kept as uid 0, mode `0o600`; read as uid 1000 the store sees `[]` and logs "Stored flow skipped … Permission denied". The command says "Certified", the server answers 404.
- Does not happen in the image as shipped (`exec` runs as `appuser`); happens with `docker exec -u 0`, or a command run on the host against a mounted `data` folder. Flows are the one store written by a command and read by a different process.
- **Journal:** not there.

### 7. A log row whose value did not change is a new entry

- **Where:** `sqlglot_flow.py:393-401` (`_logged` compares `log.new` only); `truejoin/domain/flows/flow.py:141` requires `old`, which nothing reads.
- **Verified** (`s6_log.py`): two tickets, one with log rows `open→waiting`, `waiting→waiting` twice, `waiting→closed`. Inflow `waiting` is 4 for 2 tickets, there are 2 moves `waiting > waiting`, and the median of `waiting > closed` is 1.0 day where the ticket waited 3.
- Only for a log that writes a row per save rather than per change.
- **Journal:** partly known. A1.2 item 7 says `old` is read by no figure; A1.5 item 3 says entries count events. That an unchanged row splits a visit and shortens the median is not written.

### 8. Flows read with the database's main account where a read-only one is configured

- **Where:** `service.py:194` (`self.gateways.create(config)`). By reading.
- The analytics side, which also only reads, connects with `db.readonly_config() or db` (`truejoin/bootstrap.py:779`, "This side only reads: the read-only credentials when there are any"). Flows run definition-derived SELECTs as the read-write account. Flagged for the security review; I did not go further.
- **Journal:** not there.

## Nits

- **`flow certify` without `--by` under a uid with no passwd entry ends in a traceback.** `truejoin/adapters/inbound/cli/flows.py:152` calls `getpass.getuser()`, which raises `OSError` on Python 3.13 (verified as uid 54321 with no `USER`/`LOGNAME`); `_run` at `:85` does not catch it. `_record` at `:187` already guards the same call. Nothing is certified. The image's uid 1000 has an entry.
- **A position that is no number in a kept file is served as `null`.** `_finite` (`service.py:492`) checks the file given to certify, not the kept one; layout is no part of the definition, so a hand edit to `.nan` stays certified. Verified (`s12_routes.py`): `"positions":{"requested":[null,0.0],…`. Partly known: A1.4 item 5.
- **`CLAUDE.md` Layout was not brought along.** It says "35 Protocols in 26 modules"; there are 45 in 32 (42 in 30 before this phase), and the tree names none of `domain/flows`, `application/flows`, `adapters/outbound/flows`. The "Commands" list has no `truejoin flow` line.

## Looked at and found sound

- **The four counting rules** (`s8_fuzz.py`): 600 random worlds with NULL dates, ties, documents that do not count, orphan keys, log rows; `counted`, `stock`, `inflow`, `outflow`, `transitions`, `days`, `late` in four dialects against the rules in Python. The only differences were Oracle `days` (203), which is DuckDB's `DATE` dropping the time of day, as `test_the_text_for_the_other_engines_asks_the_same_question` already says.
- **Division of a shared document** (`s9_fuzz_amount.py`): 400 worlds with NULL and zero shares, negative and NULL amounts, lines to nobody; `amount`, `undated` and the `nobodys` check: 0 differences.
- **Definition shapes** (`s10_shapes.py`): 150 random definitions (two routes, through tables, logs on either object, lists of dates), every check and figure through `FlowChecker` and `_figures`, four dialects: nothing unanswered, nothing raised.
- **Layout** (`s4_layout.py`): 20,000 random cases; no crash, no placed stage over another, none moved, forward moves to the right.
- **Binder and quoting** (`s2_quote.py`, `s14_oracle_from.py`): an apostrophe in a condition's literal binds in all four; no FROM-less SELECT in the Oracle or T-SQL text.
- **Tests:** `tests/flows` and `tests/e2e/test_flows.py`, 662 passed in 302 s. The ones I sampled (service, routes, commands, layout, rules 3 and 4) assert figures worked out beforehand and would fail with the rule removed; I found none that cannot fail.
- **Docs against code:** `flows.md`, `configuration.md`, `deployment.md`, `reference.yaml`, the ADR and the `CLAUDE.md` Flows section agree with the code on routes, statuses (404/409/422/429/502), defaults, the 29 smoke checks and what is audited. The example in `flows.md` loads and compiles.

## Not reviewed, or could not be checked

- **No real engine.** No PostgreSQL, MySQL, SQL Server or Oracle here; everything ran on DuckDB after transpiling. The T-SQL and Oracle text is unverified beyond reading it, and Oracle's median days cannot be checked this way for moves that are not whole days.
- **`make smoke`, `make demo-check`, the integration suite, the image:** not run.
- **What a timeout leaves behind at the source.** `wait_for` cancels the await; whether the statement stops (thread-based ODBC in particular) and whether `disconnect` then waits for it, I did not test.
- **Two processes certifying at once**, and a server reading while a command writes, beyond reading the code (`os.replace` is atomic; a file removed mid-listing is skipped).
- **Security**, left to the other review, apart from finding 8.
- `scripts/console_tr/tr_c.py`, `docker/smoke/*`, `scripts/smoke.py` and `CHANGELOG.md` were read, not run.

## Where I would look harder with more time

1. **Ties and day-only dates on a real engine**, with the plan's untried cases beside them (partial payment, a second quotation after a reopen, two opportunities of one lead): finding 1 suggests the rules were shaped by worlds where no two stages share a day.
2. **A read under a slow or changing source:** the ten statements of one read share no snapshot, so on live data `inflow − outflow` need not equal the change in stock within one answer; and what a cancelled statement costs each driver (see above).
3. **The store as a shared folder:** every `*.yaml` in it is a kept flow, its certification is a digest anyone who can write the file can recompute, and findings 4 to 6 all come from that folder being trusted as the store's own.
