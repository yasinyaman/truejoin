"""Tunable counting rules (G28, A1T.0): each value of each setting, against hand.yaml.

Thresholds and hand figures were committed before this was written (0952d4b). A value is
built by changing ONE named step of the statement the product's own compiler writes, and the
figures that then differ from the default are held to the ones worked out by hand, exactly.

Run: .venv/bin/python docs/plans/flows/spike/tuning/trial.py
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sys
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import sqlglot
import yaml
from sqlglot import exp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4]))

from tests.flows.support import WorldsFactory, ask, load_world  # noqa: E402
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler  # noqa: E402
from truejoin.ports.flow_sql import FlowQuery  # noqa: E402

HAND = yaml.safe_load((HERE / "hand.yaml").read_text(encoding="utf-8"))
FLOWS = {"tedarik": "supply-chain", "musteri": "lead-to-payment"}
CENT = Decimal("0.01")

# -- one step changed -------------------------------------------------------------------


def _step(tree: exp.Expression, name: str) -> exp.CTE | None:
    return next((cte for cte in tree.find(exp.With).expressions if cte.alias == name), None)


def _body(cte: exp.CTE, sql: str, dialect: str) -> None:
    cte.set("this", sqlglot.parse_one(sql, dialect=dialect))


def last_document(tree: exp.Expression, dialect: str) -> str | None:
    step = _step(tree, "firsts")
    if step is None:
        return None
    for node in list(step.find_all(exp.Min)):
        node.replace(exp.Max(this=node.this.copy()))
    return "firsts"


def keep_backdated(tree: exp.Expression, dialect: str) -> str | None:
    step = _step(tree, "kept")
    if step is None:
        return None
    _body(step, "SELECT id, step, stage, moment, on_day FROM firsts", dialect)
    return "kept"


def count_re_entry(tree: exp.Expression, dialect: str) -> str | None:
    step = _step(tree, "entries")
    if step is None:
        return None
    _body(step, "SELECT id, step, stage, moment, written FROM in_turn", dialect)
    return "entries"


def calendar_days(tree: exp.Expression, dialect: str) -> str | None:
    """After the first run (evidence/tuning-trial-first-run.txt): THRESHOLDS.md names the step
    `timed`, which only the MySQL statement has; PostgreSQL takes the median in its last
    SELECT. `moves`, which both have, is where a moment becomes its day."""
    step = _step(tree, "moves")
    if step is None:
        return None
    kind = {"postgres": "TIMESTAMP", "mysql": "DATETIME(6)"}[dialect]
    for column in list(step.this.expressions):
        if column.name in ("entered", "left_at") and not column.alias:
            column.replace(
                sqlglot.parse_one(
                    f"CAST(CAST({column.name} AS DATE) AS {kind}) AS {column.name}", dialect=dialect
                )
            )
    return "moves"


def _due(expression: dict[str, str]):
    def change(tree: exp.Expression, dialect: str) -> str | None:
        step = _step(tree, "limits")
        if step is None:
            return None
        was = step.this.sql(dialect=dialect)
        _body(step, f"SELECT id, turn, {expression[dialect]} AS due FROM ({was}) AS o", dialect)
        return "limits"

    return change


END_OF_DAY = {
    "postgres": "CASE WHEN due = CAST(CAST(due AS DATE) AS TIMESTAMP) "
    "THEN due + INTERVAL '1 day' - INTERVAL '1 microsecond' ELSE due END",
    "mysql": "CASE WHEN due = CAST(CAST(due AS DATE) AS DATETIME(6)) "
    "THEN due + INTERVAL 1 DAY - INTERVAL 1 MICROSECOND ELSE due END",
}


def grace(days: int):
    return _due({"postgres": f"due + INTERVAL '{days} days'", "mysql": f"due + INTERVAL {days} DAY"})


def _parts(how: str):
    """Each link's `part` in `documents`: a line's share of its record, written another way."""

    def change(tree: exp.Expression, dialect: str) -> str | None:
        step = _step(tree, "documents")
        if step is None:
            return None
        found = False
        for sub in list(step.find_all(exp.Subquery)):
            select = sub.this
            names = [e.alias for e in select.expressions]
            if "part" not in names:
                continue
            found = True
            ends = ", ".join(
                e.sql(dialect=dialect) for e in select.expressions if e.alias != "part"
            )
            keys = [n for n in names if n != "part"]
            near = ", ".join(n for n in keys if n.startswith("near"))
            lines = select.args["from_"].sql(dialect=dialect) if "from_" in select.args else (
                select.args["from"].sql(dialect=dialect)
            )
            distinct = f"SELECT DISTINCT {ends} {lines}"
            if how == "undivided":
                new = f"SELECT d.*, 1.0 AS part FROM ({distinct}) AS d"
            else:  # equal
                new = (
                    f"SELECT d.*, 1.0 / COUNT(*) OVER (PARTITION BY {near}) AS part "
                    f"FROM ({distinct}) AS d"
                )
            sub.set("this", sqlglot.parse_one(new, dialect=dialect))
        return "documents" if found else None

    return change


VARIANTS = {
    ("entry", "last"): last_document,
    ("backdated", "kept"): keep_backdated,
    ("re_entry", "counted"): count_re_entry,
    ("days", "calendar"): calendar_days,
    ("due_day", "end"): _due(END_OF_DAY),
    ("grace_days", "2"): grace(2),
    ("grace_days", "5"): grace(5),
    ("shared", "equal"): _parts("equal"),
    ("shared", "undivided"): _parts("undivided"),
}
DEFAULT_VALUES = {("re_entry", "ignored"), ("due_day", "start")}  # named in hand.yaml with a row


def changed(query: FlowQuery, dialect: str, change) -> tuple[FlowQuery, str | None]:
    """``query`` with one step written another way, and that step's name (None: it has none)."""
    names = (*query.moments, *query.numbers, *query.values)
    sql = query.sql
    for name in names:
        sql = re.sub(rf"(?<![:\w]):{name}\b", f"'\u00a7{name}\u00a7'", sql)
    tree = sqlglot.parse_one(sql, dialect=dialect)
    step = change(tree, dialect)
    if step is None:
        return query, None
    sql = tree.sql(dialect=dialect)
    for name in names:
        assert f"'\u00a7{name}\u00a7'" in sql, (name, step)
        sql = sql.replace(f"'\u00a7{name}\u00a7'", f":{name}")
    return replace(query, sql=sql), step


# -- the figures ------------------------------------------------------------------------


def two(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


class World:
    def __init__(self, name: str) -> None:
        self.name, self.world = name, load_world(name)
        self.flow = self.world.flows[FLOWS[name]]
        self.compiled = SqlglotFlowCompiler().compile(self.flow)
        expected = yaml.safe_load(
            (HERE.parents[4] / "tests/flows/fixtures" / name / "expected.yaml").read_text("utf-8")
        )
        self.moments, self.windows = expected["moments"], expected["windows"]

    def database(self, statement: str | None = None) -> Any:
        database = WorldsFactory(self.world).databases[self.name]
        if statement:
            database._connection.execute(
                sqlglot.transpile(statement, read=self.world.dialect, write="duckdb")[0]
            )
        return database

    async def figures(self, database: Any, change=None) -> tuple[dict[tuple[str, str], Decimal], set[str]]:
        """Every figure of the set, by ("figure.of.when", name), and the steps that changed."""
        got: dict[tuple[str, str], Decimal] = {}
        steps: set[str] = set()
        for (figure, of), query in self.compiled.queries.items():
            if figure == "undated":
                continue
            if change is not None:
                query, step = changed(query, self.world.dialect, change)
                if step:
                    steps.add(step)
            whens = (
                {name: {"at": at} for name, at in self.moments.items()}
                if query.moments == ("at",)
                else self.windows
            )
            for when, given in whens.items():
                key = ".".join(part for part in (figure, of, when) if part)
                for name, value in (await ask(database, query, **given)).items():
                    if value is not None and two(value) != 0:
                        got[key, name] = two(value)
        return got, steps


def differences(base: dict, other: dict) -> dict[str, dict[str, Decimal]]:
    found: dict[str, dict[str, Decimal]] = {}
    for key, name in sorted(set(base) | set(other)):
        if base.get((key, name), Decimal(0)) != other.get((key, name), Decimal(0)):
            found.setdefault(key, {})[name] = other.get((key, name), Decimal(0))
    return found


def by_hand(changes: dict) -> dict[str, dict[str, Decimal]]:
    return {key: {str(n): two(v) for n, v in names.items()} for key, names in changes.items()}


# -- the format -------------------------------------------------------------------------

CLOSED: dict[str, tuple[str, ...] | range] = {
    "entry": ("first", "last"),
    "backdated": ("dropped", "kept"),
    "re_entry": ("ignored", "counted"),
    "days": ("elapsed", "calendar"),
    "due_day": ("start", "end"),
    "grace_days": range(0, 366),
    "shared": ("by_line", "equal", "undivided"),
}
DEFAULTS: dict[str, Any] = {name: values[0] for name, values in CLOSED.items()}


class RulesError(ValueError):
    pass


def resolve(*layers: dict[str, Any] | None) -> dict[str, Any]:
    """Defaults, then each layer over the one before: every setting ends with one value."""
    rules = dict(DEFAULTS)
    for layer in layers:
        for name, value in (layer or {}).items():
            if name not in CLOSED:
                raise RulesError(f"unknown setting {name!r}")
            if value not in CLOSED[name] or isinstance(value, bool):
                raise RulesError(f"{name}: {value!r} is not one of its values")
            rules[name] = value
    return rules


def digest_with(flow: Any, rules: dict[str, Any]) -> str:
    """The flow's digest when every rule is the default; else one that covers what differs."""
    apart = {name: value for name, value in sorted(rules.items()) if value != DEFAULTS[name]}
    if not apart:
        return flow.digest
    text = flow.definition + "\nrules: " + json.dumps(apart, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def format_trial(flow: Any) -> list[tuple[str, bool]]:
    presets = {
        path.stem: yaml.safe_load(path.read_text(encoding="utf-8"))["rules"]
        for path in sorted((HERE / "presets").glob("*.yaml"))
    }
    held: list[tuple[str, bool]] = []
    for name, rules in presets.items():
        resolved = resolve(rules)
        whole = set(resolved) == set(CLOSED) and all(resolved[n] in CLOSED[n] for n in CLOSED)
        print(f"  {name}: {json.dumps({k: v for k, v in resolved.items() if v != DEFAULTS[k]})}")
        held.append((f"preset {name} resolves to one value a setting", whole))
    firm = {"grace_days": 3}
    written = {"days": "calendar"}
    layered = resolve(presets["uretim"], firm, written)
    held.append((
        "defaults < sector < firm < definition",
        layered["entry"] == "last" and layered["grace_days"] == 3 and layered["days"] == "calendar",
    ))
    for bad in ({"entri": "last"}, {"entry": "latest"}, {"grace_days": -1}, {"grace_days": "2"},
                {"shared": None}, {"grace_days": True}):
        try:
            resolve(bad)
            held.append((f"refused: {bad}", False))
        except RulesError:
            held.append((f"refused: {bad}", True))
    inline = resolve({"entry": "last", "backdated": "kept", "grace_days": 2})
    held.append(("a preset and the same rules written out: one digest",
                 digest_with(flow, resolve(presets["uretim"])) == digest_with(flow, inline)))
    held.append(("other rules: another digest",
                 digest_with(flow, resolve(presets["uretim"])) != digest_with(flow, resolve(presets["hizmet"]))))
    held.append(("no rules: today's digest", digest_with(flow, resolve()) == flow.digest))
    held.append(("rules that say only the defaults: today's digest",
                 digest_with(flow, resolve({"entry": "first", "grace_days": 0})) == flow.digest))
    return held


# -- the run ----------------------------------------------------------------------------


async def main() -> int:
    worlds = {name: World(name) for name in FLOWS}
    base = {name: (await world.figures(world.database()))[0] for name, world in worlds.items()}
    print("== D1: the default, the figure set of each world")
    for name, figures in base.items():
        print(f"  {name}: {len(figures)} figures that are not zero, "
              f"{len(worlds[name].compiled.queries)} statements")

    verdicts: dict[tuple[str, str], list[bool]] = {}
    moved: dict[tuple[str, str], bool] = {}
    print("\n== D2, D4: each value, the figures that differ from the default, and the step changed")
    for setting, values in HAND.items():
        for value, by_world in values.items():
            if value == "apart":
                continue
            key = (setting, str(value))
            change = None if key in DEFAULT_VALUES else VARIANTS[key]
            for name, hand in by_world.items():
                world = worlds[name]
                statement = hand.get("with") if isinstance(hand, dict) else None
                wanted = by_hand(hand["changes"] if statement else hand)
                got, steps = await world.figures(world.database(statement), change)
                found = differences(base[name], got)
                same = found == wanted
                verdicts.setdefault(key, []).append(same and len(steps) <= 1)
                moved[key] = moved.get(key, False) or bool(found)
                step = ", ".join(sorted(steps)) or "-"
                row = " (+ a row)" if statement else ""
                print(f"  {setting}={value} {name}{row}: {'as by hand' if same else 'NOT as by hand'}; "
                      f"{sum(map(len, found.values()))} figures differ; step: {step}")
                if not same:
                    print(f"      by hand: {json.dumps(wanted, default=str, sort_keys=True)}")
                    print(f"      got:     {json.dumps(found, default=str, sort_keys=True)}")

    print("\n== D3 for `shared`: two leads of one invoice standing apart (a row added)")
    apart = HAND["shared"]["apart"]
    world = worlds["musteri"]
    for value, hand in apart["billed_as_of"].items():
        change = None if value == "by_line" else VARIANTS["shared", value]
        got, _ = await world.figures(world.database(apart["with"]), change)
        billed = {n: v for (k, n), v in got.items() if k == "amount.billed.as_of"}
        same = billed == {n: two(v) for n, v in hand.items()}
        verdicts.setdefault(("shared", value), []).append(same)
        moved["shared", value] = True
        print(f"  shared={value}: {'as by hand' if same else 'NOT as by hand'}: "
              f"{json.dumps(billed, default=str, sort_keys=True)}")
    seen = {json.dumps(v, sort_keys=True) for v in apart["billed_as_of"].values()}
    print(f"  the three values give {len(seen)} different answers there")

    # Added after the first full run (every single value was as by hand): a preset sets several
    # values at once, and no single value shows that they do not disturb one another. What is
    # expected is the union of the single values' hand figures: in these worlds they are about
    # different orders and different figures (entry: P001 to P004; backdated: P008; late apart).
    print("\n== presets, their values together (expected: the union of the hand figures)")
    together = {
        "uretim": [("entry", "last"), ("backdated", "kept"), ("grace_days", "2")],
        "perakende": [("due_day", "end"), ("days", "calendar")],
        "hizmet": [("shared", "equal"), ("grace_days", "5")],
    }
    presets_held = True
    for preset, keys in together.items():
        def all_of(tree: exp.Expression, dialect: str, keys=keys) -> str | None:
            steps = [VARIANTS[key](tree, dialect) for key in keys]
            return "+".join(sorted(step for step in steps if step)) or None

        for name, world in worlds.items():
            wanted: dict[str, dict[str, Decimal]] = {}
            for setting, value in keys:
                hand = HAND[setting][value].get(name, {})
                if "with" in hand:  # a value shown only on a changed world changes nothing here
                    continue
                for key, names in by_hand(hand).items():
                    wanted.setdefault(key, {}).update(names)
            got, _ = await world.figures(world.database(), all_of)
            found = differences(base[name], got)
            presets_held = presets_held and found == wanted
            print(f"  {preset} {name}: {'as the union' if found == wanted else 'NOT as the union'}; "
                  f"{sum(map(len, found.values()))} figures differ")
            if found != wanted:
                print(f"      union: {json.dumps(wanted, default=str, sort_keys=True)}")
                print(f"      got:   {json.dumps(found, default=str, sort_keys=True)}")

    print("\n== D5: the format (three presets by hand, the order, what is refused, the digest)")
    format_held = format_trial(worlds["tedarik"].flow)
    for what, ok in format_held:
        print(f"  {'met' if ok else 'NOT MET'}: {what}")

    print("\n== thresholds")
    print(f"  {'setting = value':<24}{'D2 by hand':<14}{'D3 changes a figure':<22}")
    for key in sorted(verdicts):
        d2 = "met" if all(verdicts[key]) else "NOT MET"
        d3 = "met" if moved.get(key) or key in DEFAULT_VALUES else "NOT MET"
        print(f"  {key[0] + ' = ' + key[1]:<24}{d2:<14}{d3:<22}")
    print(f"  D5 format: {'met' if all(ok for _, ok in format_held) else 'NOT MET'}")
    print(f"  presets together (added after the first run): {'met' if presets_held else 'NOT MET'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
