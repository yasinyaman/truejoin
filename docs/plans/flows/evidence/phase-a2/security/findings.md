Model ID: claude-opus-5-6

# Security check, end of phase A2: `99f8d1b..f2afba9`, checkout `<checkout>`

**In one line:** no high and no medium finding. No caller got from a new route or field what `/metrics` by stage refuses them, nothing a caller or a definition says reached SQL outside the closed sets, and nothing hostile ran in the console. Four low findings, eight notes.

2026-12-24, on a machine with two cores shared with other work. Scripts and raw outputs are beside this file. Servers were started from source on ports 8881-8885 with made-up keys (`serve_sec.py`, `e1_hostile.py`), on the PostgreSQL at 127.0.0.1:5544. `serve_sec.py`, `h1_callers.py`, `h1b_unlabelled.sh` and their outputs were left by an earlier reviewer; I read them, ran `h1_callers.py` again on a server of mine (least 3 instead of 1) and got the same table.

## Findings

### LOW-1: a PUT whose caller goes away leaves two tracebacks in the log and nothing in the trail
- **Where:** `truejoin/adapters/inbound/http/routes/flows.py`, `_drawing` (`async for part in http.stream()`), called in `redraw`; `drawing()` turns only an `HTTPException` into an event.
- **Who:** a caller who holds `admin` and may read the flow (the body is read after that is judged). Also any such caller on a bad connection.
- **Input (`h4_gone.py`):** `PUT .../layout` with `Content-Length: 1000`, one byte sent, connection closed. Five times.
- **Output (`h4.txt`):** 10 tracebacks (`Unhandled error`, `ClientDisconnect`), 760 log lines, 0 audit events. `POST /olap/sql`, whose body the framework reads, treated the same way: 0 lines. The module says "whatever becomes of it is one event in the trail".
- No value of the request is in the tracebacks. **Fix:** catch `ClientDisconnect` in `_drawing` and make it an `HTTPException` (400), which `drawing()` then records.

### LOW-2: a layout request with a database name over 63 characters is refused without an event
- **Where:** `routes/flows.py`, `Database = Annotated[..., Query(max_length=63)]`: the framework answers 422 before the route's own code.
- **Input and output (`h2_open_public.sh`, `h2.txt`):** `PUT` and `DELETE .../layout?database=<64 x>` as `admin`: 422, 0 events. Every other refusal I made by that caller left one.
- `docs/docs/flows.md` says a refused one leaves one unless the caller has no key or lacks a permission. Nothing is changed by such a request. **Fix:** judge the length in the route, or say it in the guide.

### LOW-3: a definition's position has no bound, and one far away takes the drawing from every reader
- **Where:** `truejoin/domain/flows/flow.py`, `Layout.positions` / `place_positions` (any finite number; `within_reach` is asked only of what is saved by hand), and `console/flowmap.js`, `flowMeasure`, which makes a lane for every row.
- **Who:** whoever writes the definition; a certifier passes it, and `flow check` and `certify` do not print positions.
- **Input:** `layout: {positions: {last: [480, 1e300]}}`, certified without a word (`e1_hostile.py`). Also 3.6e10.
- **Output (`b1.txt` "d-far", `b2.txt`):** `RangeError: Invalid array length`; the title is there and the drawing is not, for every caller. The tab did not hang or crash at these two values. Values between 100,000 and 3.6e10 were not tried.
- **Fix:** hold a definition's positions to `within_reach` when it is read or certified (a kept file with one must still be readable), or bound the lanes in the console.

### LOW-4: a stage or place called `constructor` breaks the Flows screen for that flow
- **Where:** `console/flows.js`, `flowLate` (`figures.late[stage]`) and the other plain look-ups by a name from the definition: `{}["constructor"]` is a function of the language's own.
- **Input:** a stage `constructor` in a flow with a `late` rule (`e1_hostile.py`, "b-constructor"). It is the one such name the naming rule allows: `__proto__`, `toString` and `valueOf` are refused.
- **Output (`b1.txt`):** `TypeError: Cannot read properties of undefined (reading 'below')`, no box drawn. Nothing runs and nothing is given out.
- **Fix:** `Object.hasOwn` in those look-ups, or refuse the name.

### Notes
1. **A name may end in a newline.** `_NAME` in `domain/flows/flow.py:71` ends in `$` and is used with `match`, so `"vendor\n"` is accepted as a place or a stage (`v2.txt`). In SQL it is a quoted literal and harmless. But `vendor` and `vendor\n` are then two places that look the same on the screen and in what `flow check` prints. `fullmatch` closes it. Older than the phase for stages, new for places.
2. **Names have no length limit.** A place of 3,000 letters was certified and drawn (cut); one of 5,000 is written into the SQL as a literal.
3. **A FIFO put where the saved positions are hangs every read of flows** (`p1.txt`): opening it waits for a writer. It needs write access to the flows folder, and a FIFO called `.yaml` did the same before the phase.
4. **Small groups: a history makes working things out quicker, not possible.** `flows.md` admits it. Shown on 8881 with the least at 3 (`g1.txt`): 'none' (0) against 'fewer than 3' gives the second at which one object entered a stage in 21 requests by `/history`, and in 25 by `/metrics`, which the phase did not add. A place given (3) says what its two held-back stages are together. The goal's `waiting` (3,500) is the sum of held-back amounts, as the guide says.
5. **In development without authentication anybody may PUT and DELETE a layout**, for flows not masked for a caller with no role. The CORS answer there is `*`, so a page of another site may ask it of a developer's machine. This is how all writing routes stand and is documented; production refuses to start so, and any other `APP_ENV` answers 409 (`h2.txt`).
6. **`#flows/..` makes the console ask `GET /api/v1/`, and `#flows/.` the list** (`b1.txt`): `encodeURIComponent` leaves dots and the browser folds them. A GET one step up on the same host, with the caller's key. The first says "no such flow"; the second stays at "Loading…" with a `TypeError`.
7. **Older than the phase, seen on the way:** `/ui/sign-in` and `/ui/access` answer JSON without `nosniff` (`b1.txt`); `#constructor/x` and `#__proto__/x` give a `TypeError` in `console.js`.
8. **A refusal by the compiler quotes the author's own expression** ("refusals that hold SQL" in `v1.txt`). It goes to the person running the command; the routes give their own sentence instead.

## The nine points

**1. Callers** (`h1.txt`, `h1b.txt`, `h2.txt`, `t1.txt`). Fifteen kinds of caller, four flow names, ten requests each: no key, wrong key, `query` only, `read`, `admin` without `read`, both, `all`, row rules with and without `admin`, a mask on a column the flow reads with and without `admin`, a mask on one it does not read, a tenant with and without row rules. Look, by place, history, history by place and by months answered as `/metrics` by stage does, everywhere (a flow of today's states has no history: 409). `PUT` and `DELETE` answered 200 only to `admin` that is also given the look; `admin` alone, `admin` with row rules and `admin` with a masked column got 403. A database without masking labels closes all to a masked caller. The path made public: 403 for everybody. No refusal named a column, a label or a path. What a mask is judged by (`touched`) held every column of 424 new statements in four dialects (37,104 column uses read by my own parse), and is the same in both views.

**2. Small groups:** note 4. I found nothing the phase makes possible that was not possible before.

**3. Values in SQL** (`v1.txt`, `v2.txt`). The allow list's attack inputs and ten of mine (the new step names, `:to_0`, `:from_0`, `:becomes_open`) in four places of flows with places and a goal, two rule sets, both views, the one statement of a read and a history: 7,808 compilations and 5,316 distinct statements over PostgreSQL, MySQL, SQL Server and Oracle; 0 with a table that is not the flow's, a raw mark, a second statement or an unbound name, and no view that judged an input otherwise than another. From a caller only moments reach a statement, bound; `by`, `unit`, `every` and `count` are closed sets, and only the number of moments is written. From a definition, places and stages are written as quoted literals after `[a-z][a-z0-9_]*`: quotes, comments, semicolons, colons, look-alike and full-width letters, markup and NUL were refused. A place or stage called `tj_entries`, `entries` or `select` stays a literal. Tables called as a step are refused in other case, with accents, full-width letters, a dotless i, a space at the end or a number.

**4. Logs, trail, errors** (`h3.txt`, `h4.txt`, `f1.txt`). After the runs at DEBUG I searched the log and the trail for keys, words planted in bodies, positions, moments, SQL, step names and column names: none. The fall-back's line was brought about by a limit on the source and holds the database's name and the error's kind only; so does "did not answer". Layout events hold the digest and a count. A forged log line in a name came back escaped. An event for a flow that does not exist holds the name asked for, where it is one a flow may have. Flows leave no trace spans that I saw in the code; tracing was not turned on.

**5. Names and paths** (`p1.txt`). `..`, `/`, `\`, NUL, newline, 121 and 122 letters, capitals, full-width letters and both spellings of é, to the store and by the route: refused or 404, no file came or went. No name from a request becomes a path: a flow is found by comparing. `DELETE` removed the flow's own file only. A link where the saved positions are is read (64 kB at most, and only numbers under names the flow has are used), is replaced and not written through, and is itself what `DELETE` removes. A link at the temporary file, its random name guessed for it, is refused. No content of the file changed the digest, the certifier or the icons.

**6. Load** (`l1.txt`, `l2.txt`, `h3.txt`), on the fifty-stage flow with 40 records, so the server's own work. `READS_AT_ONCE` bounds the asking of the source and not what comes before it: every request first reads all kept files (known already).

| At once, by one `read` key | In all | `/health` meanwhile, longest |
|---|---|---|
| 8 of the widest history (53 moments, 119 kB) | 1.6 s | 0.1 s |
| 40 of it | 8.7 s, none refused | 1.7 s |
| 40, each of another length | 9.5 s | 0.9 s |
| 100 looks | 12.5 s, 43 told 429 | 4.7 s |
| 100 lists | 13.2 s, 46 told 429 | 3.3 s |
| 100 histories with an impossible `to` | 11.8 s, all 422 | 2.5 s |

Reading the kept files alone took 17 ms for one flow of the supply world, 184 ms for ten and 1.2 s for fifty; 1.6 s for fifty flows of fifty stages. Files of saved positions of 62 kB added nothing I could tell from noise. Bodies: 65,536 bytes accepted, 65,537 refused; 10 MB and 200 MB in chunks refused in 23 and 146 ms; deep nesting, `1e999`, `NaN`, 5,000 digits and lone surrogates 422. Sixty PUTs that sent one byte and waited were all still open after 21 s, as the server sets no limit of its own on a slow body; a look took 0.4 s and a read 1.7 s meanwhile (0.6 and 0.5 s before).

**7. The console** (`b1.txt`, `b2.txt`, Chrome 159). `flows.js`, `flowmap.js` and `svg.js` read whole. Text goes in as text nodes and attributes by `setAttribute`; no `innerHTML`, `style`, SVG `href`, `eval` or selector made from data in any console script. Addresses are made with `encodeURIComponent`. Titles, the certifier, a table and a column may be any text (the binder refuses `'` and `:name` in a table's or column's name); a flow's name is letters, digits, space, `_`, `.` and `-`; places and stages are as in point 3. A flow with markup in all the free ones, opened in English and Turkish and pressed through the views, a bucket, months and Arrange, and 21 crafted addresses: no dialog, no `securitypolicyviolation`, no element, handler or `style` made of it. The new scripts are served with the policy and `nosniff`; the `.svg` files and the licence are not served.

**8. Secrets.** The phase's added lines were searched for passwords, keys, tokens, private addresses, mail addresses and the owner's name: only made-up sample keys, the sample account `flows/flows` and paths of the work machine (`<work>/...`).

**9. Dependencies and licences** (`d1_icons.txt`, `d2_pip_audit.txt`). `pyproject.toml` and `uv.lock` are unchanged. `pip-audit` as CI runs it: no known vulnerabilities, here and in CI's job on `f2afba9`. The 32 icons and the licence are byte for byte those of `@carbon/icons` 11.94.0, whose tarball (already on this machine) has the registry's `dist.integrity`; Apache-2.0. They hold only `path` and `circle` shapes.

## Suspicions, not shown
- A table called as a step but for an invisible letter (`tj_entries` and U+200B, or a soft hyphen) is accepted (`v2.txt`). An engine whose collation ignores such letters, as some of SQL Server's may, could read the step in its place. The worst I see is a wrong figure of the author's own flow. No SQL Server was asked.
- A caller with `read` who loads the source until the one statement runs out of time puts that view on the slower way for ten minutes for everybody (`FALL_BACK_FOR`). Read in the code, not brought about.

## Not checked
- MySQL, SQL Server and Oracle on a server: their statements were written and parsed, never run.
- Load on a large source: the figures above are of 40 records. Load with several callers' keys, and over a network, was not measured.
- Two processes writing one folder at once, two system users, and a file system that folds case or Unicode.
- The image, the chart and `make smoke`; a production server with authentication on; tracing turned on; sign-in by token, directory or local user on the flow routes (only API keys were used).
- Dragging boxes with a pointer in a hostile flow, and other browsers than Chrome.
- The pictures added under `docs/` were not looked at for what they show.
- The full test suite and `bench.redteam` were not run by me.

My servers and browsers are stopped and my databases (`screen_*_8881`, `screen_evil_8885`) dropped. The server's logs were deleted with them; what they held is said above and, for LOW-1 and the fall-back, kept in `h4.txt` and `f1.txt`.
