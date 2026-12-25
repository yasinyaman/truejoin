Model ID: claude-opus-5-6

# Security check, end of phase A1T: `f1ce29e..e5bdc6e`, checkout `/home/claude/truejoin-sec` (left clean)

**In one line:** no high finding. No value outside the closed sets reached SQL, no caller got more than before, and `touched` stayed complete. One medium (certify says nothing about the rules it took from a preset), five low, five notes. All scripts are under `/tmp/security-a1t/`.

## Findings

### MEDIUM-1: `flow certify` takes whatever the preset says at that moment and does not tell the certifier
- **Where:** `truejoin/adapters/inbound/cli/flows.py:215-250`. `certify` never prints the rules and never calls `_say_ruled_otherwise`; only `check` does (`:188-192`). `_record` (`:278`) writes only the digest. `domain/flows/checks.py:164` turns `order_holds` from stop to info when `backdated: kept`.
- **Who:** anyone who may write the firm's preset folder (for example whoever edits the ConfigMap) but may not certify. No key of the product is needed.
- **Shown (`c1_commands.sh`, `c1.txt`, PostgreSQL):** `check` of a definition with `preset: firma` said `grace_days: 1`, digest `3afdeb196909`. The preset file was then changed to `grace_days: 60, entry: last, backdated: kept`. `certify` of the same definition file printed `Certified by ayse: supply-chain (39656a344fc7)`, with no rule and no note. Only the different digest gives it away, and nothing says to compare. Certifying again after another change printed just `Certified` and `Replaced`.
- **It also removes the one stop (`r1_race.py`, `r1.txt`):** with two stages in the wrong order, a preset without `backdated` gave `refused: checks say stop: order_holds`. After the preset gained `backdated: kept`, the same definition was certified with `accepted = ()`, though 8 of 8 entries came after a further stage (shown as `info`). So a preset's author can do what otherwise needs `--accept order_holds` from the certifier.
- **What limits it:** the docs say presets are read at each certification, and `flow show` and `counted_by` give the rules and sources afterwards.
- **Fix:** have `certify` print the six rules with their sources and `_say_ruled_otherwise` before it keeps anything. Put the non-default rules and the preset's name in the audit event. Either require `--accept order_holds` when `backdated: kept` comes from a preset and not the definition, or let `certify` take the digest `check` printed (`--digest`) and refuse another.

### LOW-1: one preset file with a very long hex number takes every preset down
- **Where:** `domain/flows/rules.py:80` (`str(value)` raises `ValueError` above 4300 digits), reached from `preset_in`, which `_preset` calls outside its `try`; `preset_files.py:83` catches only `PresetError`.
- **Who:** a writer of the firm's folder, or an accident.
- **Input:** `rules: {grace_days: 0xfff...}` with 5000 digits, or the same as `preset:`.
- **Shown (`p1_paths.py`, `c1.txt`):** `PresetFiles.found()` raises. `flow presets` ends in a traceback, and `check` of a definition naming the packaged `retail` fails with `Exceeds the limit (4300 digits)`. This breaks "one bad file takes nothing else down" and the port's "raises nothing". Certified flows are still served.
- **Fix:** make `shown` safe for large integers, and put `preset_in` inside the guarded block so that anything but a `PresetError` becomes one naming only the kind.

### LOW-2: a small preset file can hang the command and fill memory
- **Where:** `preset_files.py:93-97` (`yaml.safe_load`) and `:112` (`read_text` with no size limit).
- **Who:** a writer of the firm's folder.
- **Shown:** nested YAML merge keys (`<<: [*a, *a, ...]`). 470 bytes took 3.9 s; 599 bytes were still running after 45 s at 909 MB (`r1.txt`). A 300 MB title was still being read after 20 s. Every `presets` is affected, and every `check` or `certify` that names a preset. **The server is not:** it never reads presets.
- **Held:** plain alias bombs, 200,000 nested brackets, a 50 GB sparse file under a 2 GB memory limit, and a chain of 3000 `extends` (0.8 s).
- **Fix:** read at most, say, 64 kB, and load with a `SafeLoader` that refuses aliases and merge keys.

### LOW-3: the "link leads out" check can be raced, and it tells whether a path exists
- **Where:** `preset_files.py:107-112`. The path is resolved and judged, then opened again by name.
- **Who:** a writer of the folder who is not the user running the command, and who sees its output.
- **Race shown (`r1_race.py`):** swapping a plain file and a link gave the outside file's text in 151 of 8528 listings. What can come out is small: up to five unknown top-level keys, or a `preset:`/rule value, 60 characters each, and only if the file is a YAML mapping. `/etc/passwd` gave only an error kind. A **hard link** is followed too (`hard.yaml`), but needs the same file system and the kernel's leave.
- **Existence shown (`c1.txt`):** a link to `/etc/passwd` says `is a link to outside the folder`; one to `/etc/no-such` says `No such file or directory`. A definition alone cannot do this: its `preset:` is only compared with listed names.
- **Fix:** open once with no-follow on the resolved path (or check `/proc/self/fd` or `fstat` after opening), read from that descriptor, and give every link that does not end in the folder one sentence, whether or not its target exists.

### LOW-4: a certification does not say which shares it passed by
- **Where:** `application/settings.py:619-635`, `application/flows/service.py` (`certify`), `cli/flows.py:278`.
- **Who:** an administrator of the console (typed confirmation), or whoever writes the config file or passes another with `-c`.
- **Shown (`c1.txt`):** a flow whose `order_holds` said STOP (7 of 11 entries backwards) was certified with a config of `warn_share: 1, stop_share: 1`: the line says `info`, `accepted` is empty, and neither the kept file nor the audit event mentions the shares. From the console the trail names the two paths, by design not the values; from a file there is no event.
- **Smaller:** `true` is accepted as a number, so `{"warn_share": true, "stop_share": true}` answered 200 and set 1/1 (`h1.txt`).
- **Fix:** keep the shares beside the certification and in its event when they are not the defaults, say so in `certify`, and make the two fields refuse booleans.

### LOW-5: the statements cache is keyed by 48 bits of the digest (older than this phase)
- **Where:** `application/flows/statements.py:66`; the kept file's name uses the same twelve characters (`flow_store.py`, `name_of`).
- **Who:** an author of two definitions that a certifier both certifies.
- **Shown (`k1_collision.py`, `k3_collision.py`):** 2^26 hashes, 260 s on this machine, gave two definitions that differ in rules, followed object and conditions and share digest `b826303949fa`. Both were kept. The second was then judged by the first's statements and refused with "The schema is not the one the flow was certified on"; alone it reads correctly. With one followed table the two share a file, and the later replaces the earlier.
- **Not shown:** wrong figures served under a certified name, or a masked figure given out. The fingerprint stopped the case I built; twins that read the same columns would pass it. The masking answer and the SQL come from the same cached entry, so they agree with each other.
- **Fix:** key the cache by `flow.definition` (all 256 bits). Lengthen the file name, or refuse to replace a file whose full definition differs.

### Notes
1. **The compiler trusts the model.** `sqlglot_flow.py:485` formats `grace_days` as it is. With validation skipped by hand (`model_copy`), the compiler wrote `"2' DAYS' OR 1=1--"` into PostgreSQL text as odd intervals (compiled, not run; the other three dialects gave a `ParseError`), and 3.5, -4 and True compiled. I found **no way to reach this**: the file reader, kept files, presets and `resolved` all validate. A `said_rules(flow.rules)` in `FlowWriter.__init__` would close it.
2. **YAML 1.1 numbers:** `grace_days: 010` is 8 and `1:30` is 90. Both are in the set; `check` prints the result, `certify` does not (MEDIUM-1).
3. **`rules_from` and the preset's name can be changed in a kept file** and are served as `counted_by` (`preset renamed`, `rules_from forged preset` in `h1.txt`). The figures do not move. Documented.
4. **The log quotes a kept file's bad rule value and its full path** (`flow_store.py:129`). It is in the log only, not in an answer or the trail.
5. **`counted_by` tells a `read` caller the names of a firm's presets**, including the ones underneath (`preset production`). `definition` already gave the named one. No path and no title. Worth knowing if a firm puts a client's name in a file name. Also, `flow check` prints a flow's `name` raw where a preset's title is escaped (older than this phase; `certify` refuses such a name).

## What held, and how it was tried
- **Values into SQL (`v1_values.py`):** 33 forms of `grace_days` through the flow reader and a preset file (`!!python`, `!!binary`, `!!set`, floats, `1e2`, hex, octal, underscores, booleans, NaN, negative zero, full-width digits, quotes), plus merge keys, anchors, duplicate and unknown keys. Only whole numbers 0 to 365 came through; in four dialects the text holds that number and nothing else. Hand-edited kept files were refused (409 or 404). No route takes rules or a preset.
- **Allow list (`a2_attacks.py` for PostgreSQL and MySQL, `a3_attacks.py` for SQL Server and Oracle):** the 43 attack inputs, the subquery and sleep variants and each dialect's list of forbidden expressions, in four places of flows with moments, under 8 rule sets (none, each of the six settings alone, all six together), figures and checks: 14,080 compilations over all four dialects, 0 bad. No raw mark, no undeclared table, and the same verdict under every rule set. (`a2` flagged SQL Server and Oracle at first: my own test missed marks written in capitals inside a quoted string, see `a4_forms.py`; `a3` is the full rerun with that corrected.)
- **`touched` (`t1_touched.py`):** every column named in 6004 statements, found by my own parse, over all 64 combinations of rule values in each flow's own dialect and four of them in the other three, for the two worlds' three flows and one of mine with a share, dates and conditions on other columns: none missing.
- **Names and folder (`p1_paths.py`):** `..`, absolute names, case, combining and full-width letters, newline, NUL, invalid bytes, links to files, directories, `/dev/zero`, `/proc`, loops and two hops, a FIFO and a socket. Nothing outside was read (but for LOW-3) and nothing blocked.
- **Who may do what (`h1_http.py`, the real app):** `counted_by` goes only to a caller who may have the flow; row-ruled 403, masked 403, no key or a wrong one 401. Settings: GET and PUT are 403 without `admin`; unconfirmed changes **and resets** 422; `presets_path` locked; NaN, infinities, zero, null and lists 422. At 1/1 the figures and digest stayed the same.
- **Differencing:** 120 reads by two masked callers with rules set. The flow over the masked column was always 403, and changing that column's values changed no figure they were given.
- **Leaks:** after all of this no SQL, preset path, title, preset name, column name or bad value was in the trail; no preset path or title in an answer.
- **Integrity:** a changed preset moved nothing certified. Any edit to the rules made the flow a draft. In 14 reads during 25 certifications under one name, every figure matched the digest it was given with.
- **The commands:** `flow presets` needs only the config file, works with the database down and writes no audit event; it does create the empty catalogs folder.
- **Dependencies and secrets:** `pyproject.toml` and `uv.lock` unchanged; `pip-audit` on the installed environment found nothing known. The three preset files and the other new files hold no secret or real name that I saw. The smoke's new check runs only `truejoin flow presets` in the container.

## Not checked
- MySQL, SQL Server and Oracle on a server: their SQL was compiled and parsed, never run. The HTTP trials ran on DuckDB, the commands on PostgreSQL.
- The image and `make smoke` (no Docker), the chart, the console in a browser. The full test suite and `bench.redteam` were not run.
- Timing as an oracle for file existence was not measured; only the refusal texts were compared.
- A key with only `query`, and a key that has a tenant but no row rules, were not tried on the flow routes.
- Traces: flows have none that I saw, and I did not turn tracing on.
- Two processes certifying at once, and file permissions between two system users, were not tried.

The database I created (`sec_a1t`) is dropped. I started no server; the PostgreSQL on 5544 was already running and was left running.
