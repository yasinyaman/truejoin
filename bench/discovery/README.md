# Is a profile discovered right?

Discovery proposes a profile for a database it has never seen (ADR 16). This
folder is the yardstick, and it was written **before** any discovery code:

- `worlds.py`: a world is a schema and rows written by hand in a product's own
  dialect, the profile that reads it right, and figures worked out by hand
  (`expected.yaml`), including the wrong figures each trap gives.
- `score.py`: compares a proposal with the hand-written profile **by the rows
  they read**, not by their text, and applies the thresholds.
- `thresholds.yaml`: what discovery is held to. Written on 2026-12-19; not
  tuned afterwards. `tests/dashboards/test_discovery_bench.py` pins the values.
  Amended once, on 2026-12-20, before the held-out worlds were run and with
  the owner's approval: **breakdowns are measured by themselves**. Which four
  breakdowns a dashboard shows is a choice the data does not settle, so an
  expected breakdown counts when it is among the first twelve offered (the
  profile's own first; one listed under another as putting the same rows
  together shares its place). The date and the measures are still held to
  being right, and the joins they need to being found.
- `heldout/`: three worlds discovery is not developed against.

## Seen and held out

| World | Dialect | Where | What it is like |
|---|---|---|---|
| odoo | PostgreSQL | `tests/dashboards/fixtures/` | status as text, rate divides, names kept as JSON per language |
| erpnext | MySQL | `tests/dashboards/fixtures/` | no foreign keys, spaces in names, one child table for every parent kind, rate multiplies |
| northwind | PostgreSQL | `heldout/` | line has no id, no line total (price x quantity x discount), no status, no order total |
| dolibarr | MySQL | `heldout/` | table prefix, `fk_*` keys, status as a number, amounts in two currencies, a second document of the same shape |
| logo | SQL Server | `heldout/` | numbered upper-case names, nothing in a name says what it points at, a document kind that flips the sign, purchases beside sales |

The seen worlds are also real installations (Odoo 19 with ~600 tables, ERPNext
15 with ~700): ranking a fact table among eleven tables proves little, so the
seen schemas are scored on those too.

**The held-out rule.** Discovery code, its tests and its tuning do not read
`heldout/`. A test fails if any file but the answer-sheet check and the Phase 4
runner names it. They are run once, when discovery is frozen.

**What "held out" is worth here.** The worlds were written by the same author
as the discovery to come, so the hold-out is one of procedure, not of
ignorance. They are small (8 to 11 tables). The `logo` names follow a
convention as remembered, not a vendor's file, and that world has only been
run transpiled to DuckDB (there is no SQL Server here); `dolibarr` also ran on
MariaDB. Each world's figures were worked out by hand first and matched on
the first run.

## The held-out run (2026-12-20)

`heldout_run.py` ran once, with discovery frozen at the commit recorded in
`heldout_result.json`. The thresholds were not met:

| World | Fact | Joins | Date and measures | Breakdowns offered | Wrong | Wrong and not flagged | Questions |
|---|---|---|---|---|---|---|---|
| northwind | not a candidate | 0/1 | 0/3 | 0/3 | fact, rows, measure, date | fact | 0 |
| dolibarr | 1st | 1/1 | 3/3 | 0/3 | rows | rows | 3 |
| logo | 1st | 0/1 | 1/3 | 0/3 | rows, measure | rows | 1 |

Joins 33% (at least 90%), roles 44% (at least 80%), breakdowns 0% (at least
80%), and something wrong and not flagged in every world (none allowed).

Why, looked into after the run: none of the three declares a foreign key and
all three key their tables by number. The seen worlds hid how much discovery
leans on declared keys (one declares them, the other keys by text).

- Lines are tied to a document only when they add up to its total. That held
  in `dolibarr`. `northwind` keeps neither a line amount nor an order total,
  and in `logo` the lines do not add up to the invoice as they stand.
- A column is supposed to point at a table when it is named after that
  table's key. `fk_soc` and `CLIENTREF` are not, so no breakdown from
  another table was reached.
- A number key nobody declared was then taken for the document's state
  (`fk_soc`, `CLIENTREF`), the question was asked about it, and the rows that
  count came out wrong without being flagged.

What did hold: the fact table first in two of three, the document found by
sums, the date, the amounts and the two-currency question in `dolibarr`.

One more figure, taken after the run: for the ten joins the answer sheets
expect, the right table is among those whose key holds every value of the
column for eight, and first by coverage for six; the lists are one to eight
tables long. The data can shortlist; it cannot pick.

**These three worlds are spent.** Anything changed after this run has seen
them. A new claim about schemas discovery has not seen needs new ones.

## After the run: asked, not guessed (ADR 17)

The owner's decision on the result. On the three spent worlds, as a
development measurement with someone who knows the right profile answering,
the asking flow finds the fact table first and its document in all three
within six questions (`questions_max_undeclared`, written before they were
counted). The date and the measures are right in five of nine, the expected
breakdowns among those offered in three of nine, and two worlds still have
something wrong that is not flagged. `docs/plans/dashboards/GUNLUK.md` says
which and why.

## Measuring a model (`model_run.py`)

Whether a model picks the links on those lists as well as a person, measured
before any of it is used in place of a person. Run it where the model is:

```bash
uv run --frozen --extra llm python -m bench.discovery.model_run \
    --base-url http://HOST:8000/v1 --model NAME --repeat 3
```

Any OpenAI-compatible server will do (vLLM, LM Studio; `--provider ollama`
for Ollama). Three answerers go through every world, and every other question
is answered by someone who knows the right profile, so the difference is the
links alone:

| Answerer | Who picks the links |
|---|---|
| `person` | someone who knows: the best that can be reached |
| `ticks` | the list as ticked by the name rule: what `--no-input` takes today |
| `model` | the model, given table and column names, row counts and the share of rows a column reaches; nothing read from a row |

The right links are a world's declared foreign keys (hidden from discovery)
and its answer sheet's joins. A world that declares none has only its sheet,
so there a right link the sheet does not use counts against the model.

What the model is held to was written before it was run on anything
(`CRITERIA`, pinned by a test): at least 90% of the links it picks right; at
least ten points more of the right links found than the ticks find; every
answer readable; and the bench's own thresholds on the drafts it leads to.

The worlds it runs by default have all been looked at. `--worlds DIR ...`
adds folders laid out like `heldout/*`, and `--only` runs those alone: only
worlds discovery was not developed against say anything about schemas it
has not seen. Every prompt and every answer is written to the result file
(`model_result.json`), to be read.

### First run: Claude Sonnet, 2026-12-20

Sonnet answered the prompts by `--replay` (`results/sonnet-2026-12-20*.json`):
a fresh agent was given the prompt file and nothing else.

| Answerer | Right of those picked | Right links found | Questions to a person |
|---|---|---|---|
| ticks (name rule) | 7/7 (100%) | 7/14 (50%) | 3 / 3 / 6 / 6 |
| model | 14/19 (74%) | 14/14 (100%) | 3 / 3 / 6 / 6 |

By the criteria written before it ran, the model **did not pass**: 74% of its
picks right, against 90%. All five picks counted wrong are in the three
worlds that declare no keys, where only the answer sheet says what is right,
and none of them is a link the sheet uses: `employee_id` of `orders` is an
`employees`, `fk_user_author` of `llx_commande` is an `llx_user`, and three
in `logo`. Read by a person they look right, but the sheet does not say so
and the criterion was not changed after the run.

What this does not say: Sonnet runs in the cloud, not on premises; Northwind
and Dolibarr are public schemas a large model may have seen; and every world
here had been looked at while discovery was developed.

### Second run: Qwen3.8-27B, on premises, 2026-12-20

Run by the owner on his own server (temperature 0, three runs). In all six
questions it picked exactly the lines Sonnet picked, and all three runs were
the same; its stated reasons are worded differently, so its answers were not
replayed. Precision 14/19 (74%), recall 14/14 (100%), nothing unreadable: it
does not pass either. A reasoning model needs room: at 400 answer tokens it
spent them all thinking and answered nothing (the run used 16,000).

### The five picks counted wrong, checked against sources the models did not write

A secondary figure beside the result, which stays as it is:

| Pick | Source | |
|---|---|---|
| northwind: `orders.employee_id` is an `employees` | Northwind's published schema | right |
| dolibarr: `llx_commande.fk_user_author` is an `llx_user` | Dolibarr's own table documentation | right |
| logo: `ORFLINE.STOCKREF` is an `ITEMS` | this world's schema note, written before any model ran | right |
| logo: `STLINE.CLIENTREF` is a `CLCARD` | the answer sheet ties the same column name (on the invoice) to `CLCARD` | right, by the world's own naming |
| logo: `ORFLINE.ORDFICHEREF` is an `ORFICHE` | only the name, the same evidence the models used | not confirmed, not counted |

| Against | Precision |
|---|---|
| the answer sheet as written (the result) | 14/19 (74%) |
| what independent sources confirm | 17/19 (89%) |
| that and the world's own naming | 18/19 (95%) |

Right at the threshold. Two models agreeing and finding every right link says
picking links is a task a model does well; whether it holds on schemas no one
has looked at is what the next run on unseen worlds is for.

### Next: three unseen worlds, run once

`unseen/` holds three worlds written for the decisive run, by an agent the
developer did not read (`unseen/README.md` says how, and the command). Their
answer sheets are checked against their own data and nothing else; one run
with the on-premises model decides, and then they are spent.

### The unseen run: Qwen3.8-27B, 2026-12-20 — the thresholds were not met

Run once by the owner on premises, at `e05e290`, temperature 0, three runs,
all the same (`results/unseen-qwen3.8-27b.json`). Discovery was not changed
between writing the worlds and this run.

| World | Answerer | Links right/picked | Right links found | Date and measures | Breakdowns | Unflagged | Questions |
|---|---|---|---|---|---|---|---|
| alpha | person / ticks / model | – / 1/1 / 3/5 | – / 1/2 / 2/2 | 1/3 | 2/3 / 0/3 / 2/3 | measure | 8 / 6 / 6 |
| bravo | person / ticks / model | – / 0/0 / 3/5 | – / 0/3 / 3/3 | 3/3 | 3/3 / 0/3 / 3/3 | – | 5 / 4 / 4 |
| charlie | all three | – | – | 0/3 | 0/3 | fact | 0 |

The model: 6 of its 10 picks right by the answer sheets (60%, against 90%),
every right link on the lists found (the name rule found 1 of 6). The four
picks counted wrong (`cikis_depo` and `hedef_depo` of a dispatch note are a
warehouse, `intDispensedBy` is a member of staff, `intOwnerNo` of a pet is
its owner) are links in those schemas that the dashboards did not need, so
the sheets did not list them. The criterion asks for precision against a
complete list of links, and these answer sheets, like the held-out ones,
list only the joins a dashboard needs: that is a fault of how the criterion
was set up, not something to correct after the run. Future answer sheets list
every link.

Discovery itself: right in `bravo`; in `alpha` the amount is
`(gross − tare) × price × (1 − discount %)`, which none of its computed
amounts can be, and it was not flagged; in `charlie` (Oracle) nothing was
found, because keys declared `NUMBER(8)` reach the bench as `DECIMAL(8,0)`
and were read as amounts, so the lines' document was never sought. Read
as an integer, the lines table is found and its two joins with it (measured
after the run, so not a result), but the date, the measure and the rows are
still wrong.

### After the unseen run (development, not a result)

These worlds are spent: what follows was measured on them after the run, to
find causes, and says nothing about worlds not yet seen.

- **Keys kept as fixed point.** `NUMBER(8)`, `DECIMAL(8,0)`, `NUMERIC(12)`
  are read as integers. Only `charlie` declares such columns; the other seven
  worlds score the same as before. In `charlie` the lines table and both its
  joins are found.
- **Amounts worked out, borne out.** Beside the products offered as before,
  discovery now tries further shapes against the documents' totals: a
  percentage off, a price per 1, 10, 100 or 1000 units, a weight less tare.
  One is offered only when the totals bear it out, over all lines or over the
  lines with one value of a column (the one most documents have). A quantity
  up to 100 looks like a percentage and a code like a unit, so nothing is
  offered on its shape alone. In `charlie` it finds
  `MENGE × EPREIS ÷ PREINH, less RABATT %` on the lines where `POSART` is `A`.
  `alpha`'s total includes tax, so nothing bears its formula out there.
- **A fault in the yardstick, left as it is.** `score.py` matches rows by the
  text of `row_id`. `charlie`'s sheet writes `BELID * 1000 + POSNR`, discovery
  `BELID-POSNR`: the same rows, every one counted missing, and the date and
  measures with them. Written the same way, `charlie` scores roles 2/3,
  breakdowns 3/3, nothing wrong. The yardstick is not changed without the
  owner's word.
