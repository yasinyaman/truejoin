Model ID: claude-opus-5-6

Review of f1ce29e..e5bdc6e (checkout /home/claude/truejoin-review at e5bdc6e). Scripts and outputs: /tmp/review-a1t/. Run from the checkout with `PYTHONPATH=. .venv/bin/python <script>`.
Result: 3 important findings, 4 minor, 5 notes. No figure differed between dialects, and no certified flow was served with rules other than its own.

# Findings

## 1. IMPORTANT: `shared: equal` gives the WHOLE amount to each record on a plain `match` that fans out, and silences the check that warned of it
Where: truejoin/adapters/outbound/sqlglot_flow.py:566-574 (`_lines` returns None when the link is left from its own `from`), used at :549; truejoin/domain/flows/checks.py:81-82 (`walked`).
Input: payment of 3000 with `no = 7`; link {from: pay, to: p, match: {no: no}}; two followed objects with `no = 7`. `rules: {shared: equal}`.
Scripts: figures.py (case "one invoice number of two orders"), fans.py.
Output, the same in all four dialects read by DuckDB and on real PostgreSQL 16:
  equal: got a=3000, b=3000; by hand a=1500, b=1500
  by_line -> link_fans WARN "One pay leads to as many as 2 records, and no share says how a measure is divided among them"
  equal   -> link_fans info "One pay leads to as many as 2 records"; nobodys pass; no stops
Why it matters: 6000 is shown of 3000. That is the total the owner refused as `shared: undivided`. The undivided figure was there before this phase; new is that the definition now says "divided evenly", it is not, and the only warning goes away. flows.md:229-231 says the records a document leads to each get an equal part. The docstring of `walked` itself names this case ("or not at all where a record names the next one itself") and then drops it for `equal`.
Right: divide by the number of matched records under `equal`; or, at the least, keep the WARN for forward `match` links whatever `shared` says, and say in the guide that such a link is not divided.

## 2. IMPORTANT: a file that sets one half of the threshold pair makes the server drop EVERY setting kept from the console, masking included
Where: truejoin/application/settings.py, `FlowChecksConfig._a_pair`, with truejoin/bootstrap.py:181-185. False sentence: docs/docs/configuration.md:70-72 ("together, in the file as in the console: a change of one that would break it is refused and the old pair stands").
Input: the console keeps masking.enabled=true, min_group=20, warn_share=0.6, stop_share=0.9. The operator then writes only `settings.flows.checks.stop_share: 0.5` in the file (valid with the default 0.2) and restarts.
Script: pair_file.py. Output:
  before: masking.enabled True  | warn 0.6 stop 0.9 | min_group 20
  after:  "The settings changed from the console do not apply: ... they are 0.6 and 0.5"
          masking.enabled False | warn 0.2 stop 0.5 | min_group 5
  changing another setting refused (max_limit, same 0.6/0.5 message)
  `config validate` on that file: "valid"
Why it matters: masking set from the console is off, with one log line. The fall-back to the file's settings is older than this phase; the phase adds an ordinary pair of settings that reaches it and documents the opposite. What was run is build_container, which the server and the commands both use; I did not read a masked column over HTTP afterwards.
Right: leave out only the settings that do not fit (here the flows.checks pair), or refuse to start; have `config validate` look at the merged settings when it has the key; correct the sentence.

## 3. IMPORTANT by the brief's scale (a documented guarantee is false, and a traceback), on unlikely input: one preset file with a very long hex number takes every preset down
Where: truejoin/domain/flows/rules.py:80 (`str(value)` in `shown`); truejoin/adapters/outbound/flows/preset_files.py:98 (`preset_in` is outside the `except Exception`) and :83 (only PresetError is caught).
Input: firm/big.yaml with `preset: big` and `rules: {grace_days: 0xfff...}` (4000 hex digits). The same with that number under `preset:` or `extends:`.
Scripts: presets_edges.py (hugehex, hugehex_preset, hugehex_extends); the commands themselves in cli.out. Output:
  truejoin flow presets -> Python traceback, "ValueError: Exceeds the limit (4300 digits) for integer string conversion", exit 1
  flow check / certify of a definition with `preset: retail` (a packaged one) -> "Error: Exceeds the limit (4300 digits)...", naming no file
False: flows.md:302 "One such file takes no other down"; CLAUDE.md "One bad file is told with its reason and takes nothing else down"; the port's "Raises nothing for a file ... that cannot be read".
Right: make `shown` safe for any int, and put `preset_in` under the same catch-all as the YAML load.

## 4. MINOR: under `equal`, lines with a half-empty composite key are several parts, not one
Where: sqlglot_flow.py:603 (`_evenly` groups by the raw far columns).
Input: `through.to: {no: no, k: k}`; a payment of 1200 with lines (1,'x'), (NULL,'q'), (NULL,'r'). Script: figures.py ("half-null composite key").
Output: order 1 gets 400 in all four texts and on PostgreSQL; by flows.md:233 ("lines that name no record are together one part") it is 600.
Right: treat a row with any NULL in the far key as naming none, one group; or say in the guide how such lines count. With a single-column key the sentence holds.

## 5. MINOR: the file `flow show` prints cannot be certified again once its preset is gone
Where: truejoin/adapters/inbound/cli/flows.py:322 (help: "the file it can be certified from again") with application/flows/service.py:246.
Input: certify with `preset: acme`, save `flow show`, delete firm/acme.yaml, certify the saved file. It says all six rules itself. Output (cli.out): "Error: preset: there is no preset called 'acme' here ...", exit 1, for check and certify.
The guide does say a definition naming a missing preset is refused; the help text and "a preset that is removed later changes ... nothing flow show says" lead a reader to expect otherwise.
Right: do not require the preset where every rule is written, or have `show` leave `preset:` out or comment it.

## 6. MINOR: no size limit on a preset file
Where: preset_files.py:112. Script: presets_edges.py. A 1 MB file held the listing 5 s, a 4 MB one 25 s (two cores, other work running). By extrapolation, not run, 50 MB is around five minutes. Every check or certification that names ANY preset waits for it, and nothing says which file. No server route reads presets.
Right: refuse a file over some small size (64 KB is ample).

## 7. MINOR: if the package's preset folder cannot be listed, a firm's file may take a packaged name
Where: domain/flows/presets.py:114-115 (packaged names are only those that were read or refused by name). Script: misc.py, a missing folder standing in for the package's, firm/production.yaml with grace_days 300. Output: 'production' usable, origin firm, grace_days 300; `package/` is listed as unreadable.
`flow check` of `preset: production` would then count by the firm's rules under the source "preset production". Needs a broken installation.
Right: with the package folder unread, refuse to resolve any preset.

## Notes
- N1. A key written twice is taken silently, the last one: `rules: {grace_days: 2, grace_days: 9}` is 9, in a preset and in a definition.
- N2. YAML 1.1 numbers: `grace_days: 010` is 8 and `1:30` is 90. The result is printed by `flow check` and `flow presets`, not by `certify`.
- N3. `rules:` with nothing (or `null`) is refused in a definition and accepted in a preset. The refusal reads "rules: Value error, rules: a mapping of ...".
- N4. `warn_share: yes` / `true` is taken as 1.0 (file, and console service), and `"0.3"` as 0.3; the rules refuse the same looseness by type. `warn: 0.1` (a misspelt key) passes `config validate` in silence.
- N5. A flow of today's states with rules has the same SQL but another digest, so a rule that changes nothing makes it a draft.

# Suspicions (not reproduced)
- `equal` where a `through.to` names a non-unique column: one bridge line would match two records and each get the line's whole part, and `link_fans` counts pairs of keys, so it might say 1. By reading only; `by_line` would do the same.
- A kept file forged with a preset not looked up AND a recomputed certification digest: the routes answer 409, but `flow show` ends in an uncaught FlowError (serve.out, "forged"). Reproduced, but it takes somebody computing the sha256 by hand, so I do not count it as a finding.

# Checked and found sound
- Figures: 194 comparisons with figures written down before the run, over the four texts (DuckDB) and real PostgreSQL 16; 10 differ, all of them findings 1 and 4. Covered: three shipments with `entry: last`; a day-only last document on the day of another stage's time; stages crossing under `kept` and `dropped`; calendar days over a month end, a year end and 29 February; due one microsecond before midnight, at midnight, with several `after`; grace 365, year 9999 and 9998; three shared steps with repeated and NULL lines; a `match` with a `share`; two routes.
- Default path: 224 entries (digests, figure and check statements of both worlds' flows in four dialects) are byte for byte those of f1ce29e.
- Digest: every spelling of a default gives 395c3d32777d or is refused with its place; 224 rule combinations gave 224 digests, so `Statements` (keyed by digest and dialect) does not mix them.
- Kept files edited by hand (serve.py): rules changed or removed -> 409 and a draft; only preset or sources changed -> still certified, as documented; an impossible rule -> skipped with a log line. A flow kept without sources says "not kept" / null.
- Reading touches no preset: list, look, metrics and `flow show` answered with PresetFiles.found replaced by one that raises.
- Presets: BOM, CRLF, tabs, alias bomb, 64/65-character names, trailing newline, look-alikes, case, ring, chain of 200, FIFO, folder as a file or a link, dangling and looping links, a non-UTF-8 name, deep nesting: each refused or read rightly, the others left usable.
- Thresholds: equal pairs, (1, 1), 5e-324 and 1e-9 accepted; NaN, infinity, 0, and warn > stop refused. All four gradings by a share take the setting; no other constant is left. Dashboards' checks have no change in the diff. A running check reads the pair once at its start (by reading the code).
- Existing tests: tests/flows/domain, tests/flows/adapters, test_presets, test_thresholds, test_flow_rules_kept: 1313 passed in 13 min.
- Docs sentences tried: about a dozen on rules, presets, sources and shares; the false ones are in findings 1 to 4.

# Not checked
- SQL Server, Oracle and MySQL themselves: only their text, read by DuckDB. The year 9999 and 9998 cases did not run for tsql (DuckDB cannot hold them in its nanosecond type).
- The backwards counts of `order_holds` on real PostgreSQL (DuckDB only), columns with a time zone, and rules on flows with `history` stages beyond the existing tests.
- A 50 MB preset file; a folder changing during a listing; thresholds changed during a running check.
- The console in a browser, the Turkish texts, `make smoke`, `make demo-check`, the integration suite, tests/e2e and the rest of the suite.
- I read the code diff in full except the console's guide.js and tr.js and the scripts/console_tr files; the plan's Turkish records (ANALIZ 5.11) and most of the new tests only in part.

# State left
Nothing changed under version control. The databases review_fig and review_cli are dropped. I started the PostgreSQL on 5544, which was not answering, and left it running because other work has databases there.
