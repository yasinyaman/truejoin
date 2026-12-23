"""Places: stages gathered into places by one added step (way B), tried.

Run from the checkout: ``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/places/trial.py``
(a PostgreSQL 16 on 127.0.0.1:5544 with the sample account ``flows`` is used for the real run
and the grown case; without one those parts say so). ``THRESHOLDS.md`` and ``hand.yaml`` were
committed before this ran.

Nothing in the package is changed: the step is added to ``FlowWriter._entries`` here, for the run.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import statistics
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import sqlglot
import yaml

from tests.flows.adapters.test_flow_rules import reading
from tests.flows.adapters.test_same_day import Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import BindingDuckDb, ask, load_world, moments_of, speaking
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import FlowWriter, SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.domain.flows.flow import Flow

HERE = Path(__file__).parent
HAND = yaml.safe_load((HERE / "hand.yaml").read_text(encoding="utf-8"))
PG = dict(host="127.0.0.1", port=5544, user="flows", password="flows")  # made-up sample account
PLACES = {
    "supply-chain": {
        "vendor": ["requested", "approved"], "warehouse": ["received", "stored"],
        "factory": ["produced"], "customer": ["delivered"], "returned": ["returned"],
    },
    "lead-to-payment": {
        "lead": ["new", "open"], "offer": ["quoted"], "order": ["ordered"],
        "cash": ["invoiced", "paid"], "gone": ["lost", "cancelled"],
    },
    "hand": HAND["places"],
    "grown": {"lead": ["new", "open"], "offer": ["quoted"], "sold": ["ordered", "paid"], "gone": ["lost"]},
}  # fmt: skip

# ---- the step, as it would be written ------------------------------------------------------

_entries_today = FlowWriter._entries
_USE: dict[str, bool] = {"places": False}


def _entries_by_place(self: FlowWriter) -> list[tuple[str, Any]]:
    steps = _entries_today(self)
    places = PLACES.get(self._flow.name)
    if not _USE["places"] or not places:
        return steps
    assert steps[-1][0] == "entries"
    place_of = {stage: place for place, stages in places.items() for stage in stages}
    whens = " ".join(f"WHEN '{s.id}' THEN '{place_of.get(s.id, s.id)}'" for s in self._flow.stages)
    return [
        *steps[:-1],
        ("stage_entries", steps[-1][1]),
        # The place each entry is in; the order stays the stages' own.
        ("in_place", self._parsed(f"SELECT id, step, CASE stage {whens} END AS stage, moment, written FROM stage_entries")),
        ("place_turns", self._parsed(
            "SELECT id, step, stage, moment, written, "
            "LAG(stage) OVER (PARTITION BY id ORDER BY moment, step) AS stood_in FROM in_place"
        )),
        # A place is entered once: of entries that follow one another in it, the first.
        ("entries", self._parsed(
            "SELECT id, step, stage, moment, written FROM place_turns "
            "WHERE stood_in IS NULL OR stood_in <> stage"
        )),
    ]  # fmt: skip


FlowWriter._entries = _entries_by_place  # type: ignore[method-assign]


def compiled(flow: Flow, places: bool) -> Any:
    _USE["places"] = places
    try:
        return SqlglotFlowCompiler().compile(flow)
    finally:
        _USE["places"] = False


# ---- asking --------------------------------------------------------------------------------

Figures = dict[str, dict[str, Decimal | None]]


def whens_of(expected: dict[str, Any], query: Any) -> dict[str, dict[str, str]]:
    if query.moments == ("at",):
        return {name: {"at": at} for name, at in expected["moments"].items()}
    return expected["windows"] if query.moments else {"": {}}


async def figures(database: Any, flow: Flow, expected: dict[str, Any], places: bool) -> Figures:
    """Every figure, at every moment and window, the zeros left out; ``late`` is a stage's."""
    found: Figures = {}
    for (figure, of), query in compiled(flow, places).queries.items():
        if figure in ("undated", "late"):
            continue
        for when, given in whens_of(expected, query).items():
            found[".".join(p for p in (figure, of, when) if p)] = await ask(
                database, query, **given
            )
    return found


async def parts(
    database: Any, flow: Flow, expected: dict[str, Any]
) -> dict[str, dict[str, Decimal]]:
    """How many of those standing in each stage have a part in a measure (the amount's third column)."""
    found: dict[str, dict[str, Decimal]] = {}
    for places in (False, True):
        for (figure, of), query in compiled(flow, places).queries.items():
            if figure != "amount":
                continue
            for when, given in whens_of(expected, query).items():
                rows = await database.execute_query(query.sql, query.bind(moments_of(given)))
                found[f"{'place' if places else 'stage'}.{of}.{when}"] = {
                    str(list(r.values())[0]): Decimal(str(list(r.values())[2])) for r in rows
                }
    return found


async def entries(database: Any, flow: Flow) -> list[dict[str, Any]]:
    """The fine flow's entries as its own steps leave them: what the Python reading starts from."""
    query = compiled(flow, False).queries["counted", None]
    tree = sqlglot.parse_one(query.sql, read=flow.dialect)
    wanted = sqlglot.parse_one("SELECT id, step, stage, moment FROM entries", read=flow.dialect)
    key = "with_" if "with_" in tree.args else "with"
    wanted.set(key, tree.args[key])
    sql = wanted.sql(dialect=flow.dialect)
    values = {name: value for name, value in query.values.items() if f":{name}" in sql}
    return [
        {str(k).lower(): v for k, v in row.items()}
        for row in await database.execute_query(sql, values)
    ]


def read_in_python(
    rows: list[dict[str, Any]], flow: Flow, window: dict[str, str]
) -> dict[str, dict[str, float]]:
    """Moves between places and their median days in a window, from the entries, by the rule's words."""
    place_of = {s: p for p, stages in PLACES[flow.name].items() for s in stages}
    given = moments_of(window)
    by_calendar = flow.counted_by.days == "calendar"
    by_object: dict[Any, list[dict[str, Any]]] = {}
    for row in sorted(rows, key=lambda r: (r["moment"], r["step"])):
        by_object.setdefault(row["id"], []).append(row)
    took: dict[str, list[float]] = {}
    for own in by_object.values():
        kept: list[tuple[str, dt.datetime]] = []
        for row in own:
            place = place_of.get(row["stage"], row["stage"])
            if not kept or kept[-1][0] != place:
                kept.append((place, row["moment"]))
        for (place, entered), (after, left) in zip(kept, kept[1:], strict=False):
            if given["from"] <= left < given["to"]:
                if by_calendar:
                    days = float((left.date() - entered.date()).days)
                else:
                    days = (left - entered).total_seconds() / 86400
                took.setdefault(f"{place} > {after}", []).append(days)
    return {
        "transitions": {move: float(len(days)) for move, days in took.items()},
        "days": {move: statistics.median(days) for move, days in took.items()},
    }


async def raw_days(database: Any, flow: Flow, window: dict[str, str]) -> dict[str, float]:
    """The place view's median days as the statement gives them, not rounded."""
    query = compiled(flow, True).queries["days", None]
    rows = await database.execute_query(query.sql, query.bind(moments_of(window)))
    return {" > ".join(map(str, list(r.values())[:2])): float(list(r.values())[2]) for r in rows}


def summed(fine: dict[str, Decimal | None], places: dict[str, list[str]]) -> dict[str, Decimal]:
    place_of = {s: p for p, stages in places.items() for s in stages}
    out: dict[str, Decimal] = {}
    for stage, value in fine.items():
        place = place_of.get(stage, stage)
        out[place] = out.get(place, Decimal(0)) + (value or Decimal(0))
    return {k: v for k, v in out.items() if v}


def between(
    fine: dict[str, Decimal | None], places: dict[str, list[str]]
) -> tuple[dict[str, Decimal], dict[str, Decimal], dict[str, Decimal]]:
    """The fine moves summed by place: across places, and inside a place by where they arrive and leave."""
    place_of = {s: p for p, stages in places.items() for s in stages}
    across: dict[str, Decimal] = {}
    arrives: dict[str, Decimal] = {}
    for move, value in fine.items():
        start, end = (place_of.get(s, s) for s in move.split(" > "))
        if start == end:
            arrives[start] = arrives.get(start, Decimal(0)) + (value or 0)
        else:
            across[f"{start} > {end}"] = across.get(f"{start} > {end}", Decimal(0)) + (value or 0)
    return across, arrives, dict(arrives)


def less(whole: dict[str, Decimal], inside: dict[str, Decimal]) -> dict[str, Decimal]:
    out = {k: v - inside.get(k, Decimal(0)) for k, v in whole.items()}
    return {k: v for k, v in out.items() if v}


def clean(got: dict[str, Decimal | None]) -> dict[str, Decimal]:
    return {k: v for k, v in got.items() if v}


# ---- the hand case -------------------------------------------------------------------------


def hand_flow(dialect: str = "postgres") -> Flow:
    return Flow.model_validate(
        dict(
            format="truejoin-flow/0", name="hand", dialect=dialect, follows="ord",
            objects=dict(ord=dict(table="ord", key="id")),
            stages=[dict(id=x, object="ord", kind="milestones", at=f"{x}_at") for x in "abcd"],
        )
    )  # fmt: skip


def hand_rows() -> Rows:
    def moment(day: str | None) -> str:
        return "NULL" if day is None else f"TIMESTAMP '2026-{day} 10:00:00'"

    made = [
        "CREATE TABLE ord (id INTEGER, a_at TIMESTAMP, b_at TIMESTAMP, c_at TIMESTAMP, d_at TIMESTAMP)"
    ]
    made += [
        f"INSERT INTO ord VALUES ({o['id']}, {', '.join(moment(o[x]) for x in 'abcd')})"
        for o in HAND["orders"]
    ]
    return Rows(tuple(made), ("ord",))


HAND_WHEN = {"moments": {"": HAND["at"]}, "windows": {"": HAND["window"]}}


async def hand_figures(database: Any, flow: Flow, places: bool) -> dict[str, dict[str, float]]:
    got = await figures(database, flow, HAND_WHEN, places)
    return {name: {k: float(v) for k, v in clean(said).items()} for name, said in got.items()}


class Pg:
    def __init__(self, connection: Any) -> None:
        self.connection = connection

    async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
        sql, values = bind_named_params(query, params, "postgresql")
        return [dict(r) for r in await self.connection.fetch(sql, *values)]


async def real(name: str, statements: tuple[str, ...]) -> Any:
    import asyncpg

    first = await asyncpg.connect(database="flows", **PG)
    await first.execute(f"DROP DATABASE IF EXISTS {name}")
    await first.execute(f"CREATE DATABASE {name}")
    await first.close()
    connection = await asyncpg.connect(database=name, **PG)
    for statement in statements:
        await connection.execute(statement)
    return connection


# ---- the run -------------------------------------------------------------------------------


async def main() -> None:
    marks = dict.fromkeys(("Y1", "Y2", "Y3", "Y4", "Y5", "Y6", "Y7", "Y8"), True)
    compared = dict.fromkeys(marks, 0)

    def hold(mark: str, same: bool, what: str) -> None:
        compared[mark] += 1
        if not same:
            marks[mark] = False
            print(f"   {mark} NOT THE SAME: {what}")

    for world_name in ("tedarik", "musteri"):
        world = load_world(world_name)
        flow, expected = world.flow, world.expected
        places = PLACES[flow.name]
        print(f"{world_name}: {flow.name}, {len(flow.stages)} stages in {len(places)} places")
        by_dialect: dict[str, Figures] = {}
        fine_by_dialect: dict[str, Figures] = {}
        for dialect in DIALECTS:
            database = speaking(BindingDuckDb.holding(world), dialect)
            said = changed(flow, dialect=dialect)
            fine = await figures(database, said, expected, False)
            placed = await figures(database, said, expected, True)
            by_dialect[dialect] = placed
            fine_by_dialect[dialect] = fine
            if dialect != world.dialect:
                continue
            rows = await entries(database, said)
            had = await parts(database, said, expected)
            for name, got in placed.items():
                figure, *rest = name.split(".")
                when = rest[-1]
                if figure == "counted":
                    hold("Y1", got == fine[name], name)
                elif figure == "stock":
                    hold("Y1", clean(got) == summed(fine[name], places), name)
                elif figure == "amount":
                    hold("Y2", clean(got) == summed(fine[name], places), name)
                    key = f"{rest[0]}.{when}"
                    hold(
                        "Y2",
                        clean(had[f"place.{key}"]) == summed(had[f"stage.{key}"], places),
                        f"parts.{key}",
                    )
                elif figure == "transitions":
                    across, _, _ = between(fine[name], places)
                    hold("Y3", clean(got) == clean(across), name)
                    read = read_in_python(rows, said, expected["windows"][when])
                    hold(
                        "Y5",
                        {k: float(v) for k, v in clean(got).items()} == read["transitions"],
                        f"{name} (python)",
                    )
                elif figure in ("inflow", "outflow"):
                    _, inside, _ = between(fine[f"transitions.{when}"], places)
                    hold("Y4", clean(got) == less(summed(fine[name], places), inside), name)
                elif figure == "days":
                    read = read_in_python(rows, said, expected["windows"][when])["days"]
                    mine = await raw_days(database, said, expected["windows"][when])
                    near = mine.keys() == {k for k, v in read.items() if v} and all(
                        abs(mine[k] - read[k]) < 1e-6 for k in mine
                    )
                    hold("Y5", near, f"{name}: {mine} against {read}")
            last = sorted(expected["windows"])[-1]
            print(f"   stock {clean(placed['stock.as_of'])}")
            print(f"   moves in {last}: {clean(placed[f'transitions.{last}'])}")
            print(
                f"   days in {last}:  { {k: round(float(v), 2) for k, v in clean(placed[f'days.{last}']).items()} }"
            )
        for dialect in DIALECTS:
            for name, got in by_dialect[dialect].items():
                first = by_dialect[DIALECTS[0]][name]
                near = got.keys() == first.keys() and all(
                    abs(float(got[k] or 0) - float(first[k] or 0)) < 1e-6 for k in got
                )
                hold("Y7", near, f"{dialect} {name}")
                if not near:
                    theirs, ours = (
                        fine_by_dialect[dialect][name],
                        fine_by_dialect[DIALECTS[0]][name],
                    )
                    print(f"      places: {clean(got)}\n      against {clean(first)}")
                    print(
                        f"      the stages' own figure differs between the two as well: {clean(theirs) != clean(ours)}"
                    )
        # Y8: with no place said, what is written is what is written today.
        FlowWriter._entries = _entries_today  # type: ignore[method-assign]
        for dialect in DIALECTS:
            said = changed(flow, dialect=dialect)
            for writer in (SqlglotFlowCompiler(), SqlglotFlowCheckCompiler()):
                today = sorted((str(k), q.sql) for k, q in writer.compile(said).queries.items())
                FlowWriter._entries = _entries_by_place  # type: ignore[method-assign]
                with_step = sorted((str(k), q.sql) for k, q in writer.compile(said).queries.items())
                FlowWriter._entries = _entries_today  # type: ignore[method-assign]
                hold("Y8", today == with_step, f"{dialect} {type(writer).__name__}")
        FlowWriter._entries = _entries_by_place  # type: ignore[method-assign]

    print("hand.yaml")
    want = {
        k: {m: float(v) for m, v in said.items()} if isinstance(said, dict) else {"": float(said)}
        for k, said in HAND["expected"].items()
    }
    rows = hand_rows()
    readings: dict[str, dict[str, dict[str, float]]] = {}
    for dialect in DIALECTS:
        readings[dialect] = await hand_figures(reading(rows, dialect), hand_flow(dialect), True)
    try:
        connection = await real("places_trial", rows.statements)
        try:
            readings["real pg"] = await hand_figures(Pg(connection), hand_flow(), True)
        finally:
            await connection.close()
    except OSError as error:
        print(f"   real PostgreSQL not run ({type(error).__name__})")
    for where, got in readings.items():
        hold("Y6", got == want, f"{where}: {got}")
        print(f"   {where:<9} {'as by hand' if got == want else got}")
    # Way A on the hand case: the place read from its first stage only.
    a_flow = Flow.model_validate(
        hand_flow().model_dump(by_alias=True)
        | {"name": "hand-a", "stages": [dict(id=p.lower(), object="ord", kind="milestones", at=f"{s[0]}_at") for p, s in HAND["places"].items()]}
    )  # fmt: skip
    a = await hand_figures(reading(rows, "postgres"), a_flow, False)
    print(f"   way A (not a threshold): stock {a['stock']} against {want['stock']} by hand")

    # Way A against B on the supply world (not a threshold).
    world = load_world("tedarik")
    from places import coarser  # the design trial's coarser definition (spike/design/places.py)

    from truejoin.adapters.outbound.flows.flow_files import read_flow

    database = BindingDuckDb.holding(world)
    b = await figures(database, world.flow, world.expected, True)
    a_world = await figures(
        database, read_flow(coarser(), "supply-places.yaml"), world.expected, False
    )
    differ = sorted(k for k in b if clean(b[k]) != clean(a_world.get(k, {})))
    print(
        f"tedarik, A against B: {len(b) - len(differ)} of {len(b)} figures the same; differ: {differ or 'none'}"
    )

    print("\nthresholds")
    for mark, kept in marks.items():
        print(f"   {mark}: {'held' if kept else 'NOT HELD'} ({compared[mark]} compared)")

    await grown(marks)


async def grown(marks: dict[str, bool]) -> None:
    """Y9: the grown case on PostgreSQL, the place view's figures against the fine ones."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("measure", HERE.parent / "sameday" / "measure.py")
    assert spec and spec.loader
    measure = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(measure)
    flow: Flow = measure.GROWN
    try:
        connection = await real("places_grown", ())
    except OSError as error:
        print(f"   Y9: not run, no PostgreSQL ({type(error).__name__})")
        return
    try:
        for statement in measure.GROWN_ROWS:
            await connection.execute(statement)
        for table in ("grown", "grown_log"):
            await connection.execute(f"ANALYZE {table}")
        database = Pg(connection)
        took: dict[bool, list[float]] = {False: [], True: []}
        detail: dict[bool, dict[str, float]] = {False: {}, True: {}}
        for round_ in range(4):
            for places in (False, True):
                whole = 0.0
                for (figure, of), query in compiled(flow, places).queries.items():
                    if figure in ("late", "undated"):
                        continue
                    given = {k: measure.GIVEN[k] for k in query.takes}
                    start = time.perf_counter()
                    await database.execute_query(query.sql, query.bind(given))
                    spent = time.perf_counter() - start
                    whole += spent
                    detail[places][f"{figure}{'.' + of if of else ''}"] = spent
                if round_:
                    took[places].append(whole)
        fine, placed = statistics.median(took[False]), statistics.median(took[True])
        for name in detail[False]:
            print(
                f"   {name:<14} stages {detail[False][name] * 1000:8.1f} ms   places {detail[True][name] * 1000:8.1f} ms"
            )
        ratio = placed / fine
        print(
            f"   all, median of 3: stages {fine * 1000:.0f} ms, places {placed * 1000:.0f} ms, {ratio:.2f} times"
        )
        print(f"   Y9: {'held' if ratio <= 1.5 else 'NOT HELD'} (at most 1.5 times)")
    finally:
        await connection.close()


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(HERE.parent / "design"))
    asyncio.run(main())
