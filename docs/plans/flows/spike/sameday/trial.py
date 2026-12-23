"""Trial: how should two stages on one day be counted, and a log row that changes nothing?

`hand.yaml` beside this file was worked out by hand and committed before this ran. The ways
of counting are written here twice: plainly in Python, and as one SQL statement (DuckDB) over
a table of entries, to show the chosen way is one aggregate's worth of SQL and gives the same.
From the repository's root:

    .venv/bin/python docs/plans/flows/spike/sameday/trial.py

The ways:
  A  today: a dated entry is dropped when a further dated stage was entered at or before it;
     what is left is ordered by moment, then by the definition's order.
  B  as A, but only a further stage entered strictly before drops it.
  C  as B, and where one of two dated entries keeps only the day they are compared by day;
     within a day the definition's order decides when a day-only entry is among them.
  D  as C for dropping; for the order, a day-only entry stands right after the last timed
     entry of that day that is of an earlier stage in the definition (or at the day's start).
  +E an entry into the stage the object already stands in is no entry.
"""

from __future__ import annotations

import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import yaml

HAND = yaml.safe_load((Path(__file__).parent / "hand.yaml").read_text(encoding="utf-8"))
STEP = {"new": 1, "open": 2, "quoted": 3, "ordered": 4, "invoiced": 5, "paid": 6, "lost": 7}
LOG = {"open", "lost"}
DAY_ONLY = {"quoted", "ordered", "invoiced", "paid"}
Entry = tuple[str, int, datetime, bool, bool]  # stage, step, moment, is_log, day_only


def entries_of(written: dict[str, str | list[str]]) -> list[Entry]:
    out: list[Entry] = []
    for stage, moments in written.items():
        for moment in moments if isinstance(moments, list) else [moments]:
            at = datetime.fromisoformat(moment if len(moment) > 10 else moment + " 00:00")
            out.append((stage, STEP[stage], at, stage in LOG, stage in DAY_ONLY))
    return out


def path(entries: list[Entry], way: str, collapse: bool) -> list[tuple[str, datetime]]:
    dated = [e for e in entries if not e[3]]
    logged = [e for e in entries if e[3]]

    def before(g: Entry, f: Entry) -> bool:
        if way == "A":
            return g[2] <= f[2]
        if way == "B" or not (g[4] or f[4]):
            return g[2] < f[2]
        return g[2].date() < f[2].date()

    kept = [f for f in dated if not any(g[1] > f[1] and before(g, f) for g in dated)] + logged

    def place(e: Entry) -> tuple:
        if way in ("A", "B"):
            return (e[2], e[1])
        day = [x for x in kept if x[2].date() == e[2].date()]
        if way == "C":
            return (e[2].date(), e[1]) if any(x[4] for x in day) else (e[2].date(), e[2], e[1])
        if not e[4]:
            return (e[2], 0, e[1])
        earlier = [x[2] for x in day if not x[4] and x[1] < e[1]]
        return (max([e[2], *earlier]), 1, e[1])

    ordered = sorted(kept, key=place)
    out: list[tuple[str, datetime]] = []
    for e in ordered:
        if collapse and out and out[-1][0] == e[0]:
            continue
        out.append((e[0], place(e)[0] if way == "D" else e[2]))
    return out


SQL = """
WITH e AS (SELECT * FROM entries),
kept AS (
  SELECT f.* FROM e f WHERE f.is_log OR NOT EXISTS (
    SELECT 1 FROM e g WHERE g.id = f.id AND NOT g.is_log AND g.step > f.step AND
      CASE WHEN g.day_only OR f.day_only THEN CAST(g.moment AS DATE) < CAST(f.moment AS DATE)
           ELSE g.moment < f.moment END)
),
placed AS (
  SELECT k.*, CASE WHEN NOT k.day_only THEN k.moment ELSE GREATEST(k.moment, COALESCE((
      SELECT MAX(t.moment) FROM kept t WHERE t.id = k.id AND NOT t.day_only AND t.step < k.step
        AND CAST(t.moment AS DATE) = CAST(k.moment AS DATE)), k.moment)) END AS placed_at
  FROM kept k
),
ordered AS (
  SELECT *, LAG(stage) OVER (PARTITION BY id ORDER BY placed_at, day_only, step) AS stood_in FROM placed
)
SELECT id, stage, placed_at FROM ordered WHERE stood_in IS DISTINCT FROM stage ORDER BY id, placed_at, day_only, step
"""


def by_sql(cases: dict[str, list[Entry]]) -> dict[str, list[str]]:
    db = duckdb.connect()
    db.execute("CREATE TABLE entries (id VARCHAR, stage VARCHAR, step INT, moment TIMESTAMP, is_log BOOLEAN, day_only BOOLEAN)")
    for name, entries in cases.items():
        db.executemany("INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?)", [(name, s, n, m, lg, d) for s, n, m, lg, d in entries])
    out: dict[str, list[str]] = {name: [] for name in cases}
    for name, stage, _ in db.execute(SQL).fetchall():
        out[name].append(stage)
    return out


def main() -> int:
    cases = {name: entries_of(case["entries"]) for name, case in HAND["cases"].items()}
    cases["unchanged_rows"] = entries_of(HAND["unchanged_rows"]["entries"])
    want = {name: case["path"] for name, case in HAND["cases"].items()} | {"unchanged_rows": HAND["unchanged_rows"]["path"]}
    ways = [("A", False, "A  today"), ("B", False, "B  strictly before"), ("C", False, "C  by day, the definition's order within it"),
            ("D", False, "D  by day, after the last earlier timed entry"), ("D", True, "D+E  and no entry into the stage it stands in")]
    right: dict[str, int] = {}
    print(f"{'case':<40}" + "".join(f"{label.split()[0]:>6}" for _, _, label in ways))
    for name in cases:
        row = f"{name:<40}"
        for way, collapse, label in ways:
            got = [stage for stage, _ in path(cases[name], way, collapse)]
            ok = got == want[name]
            right[label] = right.get(label, 0) + ok
            row += f"{'ok' if ok else 'WRONG':>6}"
        print(row)
    for _, _, label in ways:
        print(f"  {label}: {right[label]} of {len(cases)} as worked out by hand")
    print("what today's way gives for the review's case:", [s for s, _ in path(cases["same_day_documents"], "A", False)])
    stay = path(cases["unchanged_rows"], "D", True)
    opened = [at for stage, at in stay if stage == "open"]
    left = next(at for stage, at in stay if stage == "lost")
    days = Decimal((left - opened[0]).total_seconds() / 86400).quantize(Decimal("0.01"))
    print(f"unchanged rows under D+E: entered open {len(opened)} time(s) (by hand {HAND['unchanged_rows']['entered_open']}), "
          f"open for {days} days (by hand {HAND['unchanged_rows']['days_open']})")
    sql = by_sql(cases)
    same = sum(sql[name] == [s for s, _ in path(cases[name], 'D', True)] for name in cases)
    print(f"D+E written as one SQL statement gives the same path in {same} of {len(cases)} cases")
    # The compiler will not be told which column keeps only the day: a moment at exactly
    # midnight is read as a day. The same statement, with the flag worked out from the value.
    from_value = SQL.replace("WITH e AS (SELECT * FROM entries)",
                             "WITH e AS (SELECT id, stage, step, moment, is_log, "
                             "moment = CAST(CAST(moment AS DATE) AS TIMESTAMP) AS day_only FROM entries)")
    db = duckdb.connect()
    db.execute("CREATE TABLE entries (id VARCHAR, stage VARCHAR, step INT, moment TIMESTAMP, is_log BOOLEAN, day_only BOOLEAN)")
    for name, entries in cases.items():
        db.executemany("INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?)", [(name, st, n, m, lg, d) for st, n, m, lg, d in entries])
    valued: dict[str, list[str]] = {name: [] for name in cases}
    for name, stage, _ in db.execute(from_value).fetchall():
        valued[name].append(stage)
    same_valued = sum(valued[name] == want[name] for name in cases)
    print(f"and with \"keeps only the day\" read from the value (a moment at midnight): {same_valued} of {len(cases)} as by hand")
    same = min(same, same_valued)
    met = (right[ways[-1][2]] == len(cases) and right[ways[0][2]] < len(cases) and same == len(cases)
           and len(opened) == HAND["unchanged_rows"]["entered_open"] and str(days) == HAND["unchanged_rows"]["days_open"])
    print("thresholds on the cases: " + ("met" if met else "NOT MET") + " (the worlds' figures are for the build to hold)")
    return 0 if met else 1


if __name__ == "__main__":
    sys.exit(main())
