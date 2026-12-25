Model ID: claude-opus-5-6

Review of 99f8d1b..f2afba9 (checkout the review's checkout at f2afba9, 2026-12-24). The code under `truejoin/` was read, but for the vendored files and `tr.js`. Scripts and raw outputs are beside this file. They run from the checkout and need `serve_own.py --port 8871 --extra` (`screen.mjs`: `--port 8872 --least 3`).
Result: 1 important finding, 4 minor, 6 notes; none is a security finding.
No figure the server gave differed from the figures by hand; the important finding is in the console, which can show one definition's figures under another's name.

The world is `own_world.py`: eight orders, two of them moving back through a log, two dates on one day, a placeless stage among placed ones, a goal, a measure of another object. An earlier reviewer left it with its figures by hand. I worked every figure out again from the guide's rules before the first run and changed none.

# Findings

## 1. IMPORTANT: a flow certified anew while its screen is open: the new definition's figures are shown under the old one's digest, certifier and names
Where: `console/flows.js:201` (`flowFigures`) and `:324` (`flowPastRead`). Every answer of `/metrics` and `/history` carries `digest`; the screen never compares it with `board.look.digest`.
Input: open `#flows/own`; certify another definition under the name; change a date (any read not kept yet will do).
Script: `anew.mjs`, parts A and B; output `anew.txt`.
- A, the same stages and one condition more (`amount > 500`): the head still says `377d74b30f9c`, the answers behind the boxes say `ab293b7d0cba`. vendor/warehouse/delivered go from 2/3/1 to 1/2/0 with no word of why.
- B, one stage more: `TypeError: Cannot read properties of undefined (reading 'row')` in `flowMap`, uncaught. `flowDraw` had drawn the tiles by then, and the dates had been set: new dates and tiles stand over the old window's boxes, with an empty status line. Every later turn that draws the new figures ends the same way.
Why it matters: that a figure comes from the certified definition named beside it is what a flow is for. What was read before stays kept, so two definitions' figures can also stand side by side (a bucket of the one, the window of the other).
Right: where an answer's digest is not the look's, open the flow again, as `flowArranged` means to.
Not held by a test: the scripts under `spike/screen` never certify while a page is open.

## 2. MINOR: positions saved after such a certification: the save succeeds and the screen breaks
Where: `flows.js:841-845`. `flowArranged` sees the other digest (`anew`), but calls `flowArranging()`, which draws the new look over the old figures, before `openFlow`.
Input: press Arrange, move a box; certify the name with one stage more; Save positions. Script: `anew.mjs`, part C.
Output: `PUT 200 41cc734f7e15`, then `TypeError: Cannot read properties of undefined (reading 'value')`. The old digest and drawing stay and nothing says it was saved. Pressing Arrange next throws again and leaves the list, dates and table out of reach.
A stage taken away instead (part D) reopened as meant.
Right: where `anew`, open the flow without drawing first.

## 3. MINOR: two saves at once can put two boxes on one cell, which the route says it refuses
Where: `application/flows/service.py:715` judges the positions before the turn, the database and the store's lock; `flow_store.py:273-284` merges under the lock and does not judge again.
Input: two PUTs at once, `{"positions":{"approved":[0,900]}}` and `{"positions":{"received":[0,900]}}`. Script: `two_puts.py`.
Output: one after the other: 200, then 422. At once: 20 of 20 times both 200, and both stages at [0, 900].
False: `flows.md:620` (422 where a stage "would lie over another"). The 20 of 20 is of requests sent together on this machine; two people would have to save within the time of one look at the database.
Right: judge what is merged, under the lock.

## 4. MINOR: certification keeps positions the console cannot draw or cannot save
Where: `service.py:1085` (`_finite` asks for finite numbers only) against `layout.py:25` (`FARTHEST`, held on PUT only); the loop over rows at `flowmap.js:113`.
Inputs and outputs:
- `layout.place_positions` of 200000, 200240 and 200480 across, one row (`screen.mjs`, "shifted"): certified, and drawn like any flow, because empty columns are left out. Every save tried in Arrange is refused: "The position of 'delivered' is not two finite numbers from -100000 to 100000". The person moved it one row down.
- `warehouse: [240, 1e13]` (`anew.mjs`, part F): certified; the screen ends in `RangeError: Invalid array length` with no boxes.
The bad position is handed on by name to later certifications. It takes an odd file to get there.
Right: hold a definition's positions to the same reach as a saved one.

## 5. MINOR: a stage called `constructor` breaks the screen
Where: `flows.js:555` and `:614`: `figures.late[s.id]` on a plain object finds `Object.prototype.constructor` where the flow has no late rule for it.
Input: a stage with `id: constructor`, a name the definition's rule allows. Script: `anew.mjs`, part E.
Output: `TypeError: Cannot read properties of undefined (reading 'below')`; no boxes. The routes answer rightly.
Right: `Object.hasOwn`, as `pictogram` does. Of the names on `Object.prototype`, it is the only one that lower-case letters, digits and `_` can spell and that starts with a letter.

## Notes
- N1. `flow check` and `certify` tell how rules and places differ from the certified flow of the name, and not that the goal does: with `goal: stored` against a certified `delivered`, only "its goal is the stage stored" (`commands.txt`; `cli/flows.py:225`). The guide promises only rules and places.
- N2. `flow check` passes a definition with `.nan` for a position; `certify` refuses it by the code (`_finite`; I ran only the check). `flows.md:572` says "refused" and not by which.
- N3. A definition may bring two places on one cell, `[0,0]` twice, and `flow check` says nothing. PUT refuses the same.
- N4. Two administrators one after the other: the second's save is refused as lying over a box that stands elsewhere on their own screen (`screen.txt`, last lines: "'warehouse' would lie over 'delivered'"). The guide's "the reason stands above the drawing" holds, but nothing says that the drawing changed meanwhile; it has to be opened again.
- N5. With very long stage titles the table "The stages in it" runs out of its card and its numbers out of the window at 1336 px (`screen-held.png`). The titles were made long on purpose.
- N6. A parameter given twice (`by=place&by=stage`, `unit=months&unit=days`) takes the last, with no word of it.

# Suspicions (by reading, not reproduced)
- `Flows.clock` is the local wall clock. Set forward during the one statement (the start of summer time), a failure that came at once would count as waited for and be remembered ten minutes. The cost is a slower read, no wrong figure.
- With no goal and every place held back but the empty ones, the amount tile should read "0" with "n held back" beside it (`flowSum`), which can be taken for a sum.

# Tried and found sound
- Figures (`figures.txt`): 39 comparisons with the figures by hand on PostgreSQL 16, by stage and by place: counts, moves and their order, median days, two measures, undated, late, the goal and one past moment. None differs. A goal that is the first stage: `reached` is its inflow, `waiting` 0. A goal that is the last stage was seen on the screen: 9,100 waiting, right by hand.
- History against `/metrics` (`figures.txt`): 136 moments, none differs: count=53, every=92, the 31st, 29 February, every 3 months, an end one microsecond after an entry; a flow with places and one without. At most the last six moments of each history were compared.
- The one statement and the history against a statement a figure (`dialects.txt`): 10,055 rows the same, none failed: seven sets of rules, two views, four dialects read by DuckDB, and PostgreSQL 16.
- Today's states: by place an object two conditions hold for is once (7, against 7 and 4 by stage); history 409; a goal refused.
- The fall-back on PostgreSQL (`fallback.txt`): remembered after the patience ran out and after a failure at 1.2 s, not after one at once; by view; tried again after ten minutes and after a clock set back an hour; two reads at once; the same figures each way. The bound `FALL_BACKS_KEPT`, the full digest and the database in the key: by reading, and by the names of the tests that hold them.
- The store (`store.txt`): 19 damaged layout files and three odd paths (a folder, a dangling link, a link to another file): the flow is read as certified, nothing raised but `FlowStoreError`. All 216 orders of three calls out of six agree with a model. Two processes, 400 calls each on one folder: no unexpected error, no file left without its flow.
- The routes (`routes.txt`): 80 requests at and past the limits, with wrong types and bodies that are not JSON or too big. No 500; the codes are those of `flows.md`; no refusal held SQL or a figure.
- The screen (`screen.txt`): titles with HTML in them are shown as text and nothing ran; held-back figures in tiles, boxes, ribbons, table and panel, with the least at three; one stage; today's states; first day after last, a day in 2099 and leaving the fields: what was shown stays.
- Commands (`commands.txt`): what `show` prints certifies again to the same digest, saved positions and pictograms included; 13 odd definitions, each refused with its place but the three of finding 4, N2 and N3.

# Not reviewed, or not run
- SQL Server, Oracle and MySQL themselves: their text was read by DuckDB only. Databases with a time zone of their own.
- The existing tests: none was run. I read parts of `tests/flows/support.py` and the test names of the fall-back; the other tests were not read, so what they hold and do not is judged only where a finding says so.
- `tr.js` and `scripts/console_tr` (the Turkish), the vendored icons, `console.css` but for a few lines, and what changed outside `truejoin/` but the CHANGELOG and the guide.
- Certifying between the calls of the store's orders, and saves during a certification by another process (known).
- On the screen: dragging with a pointer or a finger, a flow of 50 stages, playing the buckets, a narrow window, Turkish, a refused save by 403, 409 or 429, a caller with masks. Arrange was tried by keyboard only. The geometry of the ribbons was read and not checked.
- Small groups through `/history` were seen on the screen and not held to figures by hand.
- Load, timing, `make smoke`, `make demo-check`, the integration suite.
