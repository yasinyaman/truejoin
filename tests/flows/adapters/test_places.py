"""The place view: stages gathered into places by one step more.

Held to ``docs/plans/flows/spike/places/hand.yaml``, worked out by hand before the step was
tried; to the worlds' own figures by stage, which a place's are the sums of; and to the rule
read once more in plain Python. The integration tests put the same to the real engines.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from functools import cache
from pathlib import Path
from statistics import median
from typing import Any

import pytest
import sqlglot
import yaml

from tests.flows.adapters.test_flow_rules import reading
from tests.flows.adapters.test_same_day import Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import FIXTURES, FlowWorld, load_world, moments_of
from truejoin.adapters.outbound.flows.flow_files import write_flow
from truejoin.adapters.outbound.sqlglot_flow import STEPS, SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.domain.flows.flow import Flow, View
from truejoin.ports.flow_sql import CompiledFlow, FlowQuery, FlowSqlError

HAND: dict[str, Any] = yaml.safe_load(
    (
        Path(__file__).parents[3] / "docs" / "plans" / "flows" / "spike" / "places" / "hand.yaml"
    ).read_text(encoding="utf-8")
)
#: The worlds' stages gathered, as the trial's THRESHOLDS.md has them. The supply world's
#: ``returned`` is a stage with no place: a place may not be called as a stage is.
PLACES: dict[str, dict[str, list[str]]] = {
    "tedarik": {
        "vendor": ["requested", "approved"], "warehouse": ["received", "stored"],
        "factory": ["produced"], "customer": ["delivered"],
    },
    "musteri": {
        "lead": ["new", "open"], "offer": ["quoted"], "order": ["ordered"],
        "cash": ["invoiced", "paid"], "gone": ["lost", "cancelled"],
    },
}  # fmt: skip
#: What a definition, its file and its statements were before a stage could name a place, on
#: 676ce17. Another version of sqlglot may write the statements otherwise: compare the two
#: texts, and write these again from the code as it was only when nothing else has changed.
BEFORE: dict[str, dict[str, str]] = json.loads(
    (FIXTURES / "before_places.json").read_text(encoding="utf-8")
)
#: The same statements since their steps are called ``tj_…``: nothing else in them changed.
STATEMENTS: dict[str, dict[str, str]] = json.loads(
    (FIXTURES / "statements.json").read_text(encoding="utf-8")
)
Figure = dict[str, float]


def gathered(flow: Flow, places: Mapping[str, Sequence[str]], **changes: Any) -> Flow:
    """``flow`` with its stages in ``places``."""
    place_of = {stage: place for place, stages in places.items() for stage in stages}
    stages = [
        {**stage.model_dump(by_alias=True), "place": place_of.get(stage.id)}
        for stage in flow.stages
    ]
    return changed(flow, stages=stages, **changes)


def moments_in(world: FlowWorld, query: FlowQuery) -> dict[str, dict[str, str]]:
    if query.moments == ("at",):
        return {name: {"at": at} for name, at in world.expected["moments"].items()}
    return world.expected["windows"]


async def told(database: Any, query: FlowQuery, column: str, **moments: str) -> Figure:
    """One column of an answer by stage, place or move, as it is and without the zeros."""
    rows = await database.execute_query(query.sql, query.bind(moments_of(moments)))
    said = [{str(name).lower(): value for name, value in row.items()} for row in rows]
    names = [name for name in query.columns if name in ("stage", "from_stage", "to_stage")]
    found = {" > ".join(row[name] for name in names): float(row[column]) for row in said}
    assert len(found) == len(said)
    return {name: value for name, value in found.items() if value}


# -- worked out by hand ----------------------------------------------------------------


def orders_flow(dialect: str, places: Mapping[str, Sequence[str]] | None = None) -> Flow:
    """One table with four dates, its stages gathered as ``hand.yaml`` has them."""
    flow = Flow.model_validate(
        {
            "format": "truejoin-flow/0", "name": "orders", "dialect": dialect, "follows": "ord",
            "objects": {"ord": {"table": "ord", "key": "id"}},
            "stages": [
                {"id": stage, "object": "ord", "kind": "milestones", "at": f"{stage}_at"}
                for stage in "abcd"
            ],
        }
    )  # fmt: skip
    by_hand = {place.lower(): stages for place, stages in HAND["places"].items()}
    return gathered(flow, by_hand if places is None else places)


def orders_rows(orders: Sequence[Mapping[str, Any]], dialect: str = "postgres") -> Rows:
    """Orders of ``hand.yaml``'s kind, as an engine takes them. A day is at 10:00."""
    # A DATE of Oracle's is what most of its tables keep a moment in, with its time of day.
    kind = {"oracle": "DATE", "mysql": "DATETIME"}.get(dialect, "TIMESTAMP")

    def moment(day: str | None) -> str:
        if day is None:
            return "NULL"
        return f"TIMESTAMP '2026-{day if ' ' in day else f'{day} 10:00'}:00'"

    def quoted(name: str) -> str:
        return f"`{name}`" if dialect == "mysql" else f'"{name}"'

    dates = ", ".join(f"{quoted(f'{stage}_at')} {kind}" for stage in "abcd")
    table = quoted("ord")
    return Rows(
        (
            f"CREATE TABLE {table} ({quoted('id')} INTEGER, {dates})",
            *(
                f"INSERT INTO {table} VALUES "
                f"({order['id']}, {', '.join(moment(order.get(stage)) for stage in 'abcd')})"
                for order in orders
            ),
        ),
        ("ord",),
        dialect,
    )


async def orders_said(database: Any, flow: Flow, by: View = "place") -> dict[str, Any]:
    """Every figure ``hand.yaml`` gives, over its window."""
    compiled = SqlglotFlowCompiler().compile(flow, by=by)
    said: dict[str, Any] = {}
    for (figure, _), query in compiled.queries.items():
        moments = {"at": HAND["at"]} if query.moments == ("at",) else HAND["window"]
        column = "days" if figure == "days" else "objects"
        said[figure] = await told(database, query, column, **moments)
    return {**said, "counted": said["counted"][""]}


#: ``hand.yaml``'s own, its places in the letters a name is written with.
BY_HAND = {
    figure: {name.lower(): float(value) for name, value in gives.items()}
    if isinstance(gives, dict)
    else float(gives)
    for figure, gives in HAND["expected"].items()
}
#: Days with a part of one, between places whose names are not of one length (an engine may
#: fill the shorter ones up). Order 1 skips the yard's first stage: in to yard is 2.5 days
#: (1 March 08:00 to 3 March 20:00), yard to customer 0.25 (to 4 March 02:00). Order 2: 3.0
#: and 1.0. The medians of two are halfway between them: 2.75 and 0.625.
HOURS = [
    {"id": 1, "a": "03-01 08:00", "c": "03-03 20:00", "d": "03-04 02:00"},
    {"id": 2, "a": "03-05 06:00", "b": "03-08 06:00", "c": "03-08 18:00", "d": "03-09 06:00"},
]
HOURS_PLACES = {"in": ["a"], "yard": ["b", "c"], "customer": ["d"]}
HOURS_BY_HAND = {"in > yard": 2.75, "yard > customer": 0.625}


async def places_by_hand(database: Any, dialect: str) -> None:
    """``hand.yaml`` on a database that holds its orders."""
    assert await orders_said(database, orders_flow(dialect)) == BY_HAND


async def hours_by_hand(database: Any, dialect: str) -> None:
    said = await orders_said(database, orders_flow(dialect, HOURS_PLACES))
    assert said["stock"] == {"customer": 2} and said["days"].keys() == HOURS_BY_HAND.keys()
    assert said["days"] == pytest.approx(HOURS_BY_HAND, abs=1e-6)


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_the_orders_stand_and_move_as_worked_out_by_hand(dialect) -> None:
    await places_by_hand(reading(orders_rows(HAND["orders"]), dialect), dialect)


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_the_days_between_places_keep_their_part_of_a_day(dialect) -> None:
    await hours_by_hand(reading(orders_rows(HOURS), dialect), dialect)


async def test_an_order_that_skips_a_places_first_stage_is_in_the_place() -> None:
    # Order 2 goes from a straight to c. Read from the first stage of each place alone, as a
    # coarser definition would, it is never seen in q.
    database = reading(orders_rows(HAND["orders"]), "postgres")
    flow = orders_flow("postgres")
    assert (await orders_said(database, flow))["stock"] == {"p": 1, "q": 2, "r": 3}
    first = {stages[0] for stages in flow.places.values()}
    coarse = changed(
        flow, stages=[s.model_dump(by_alias=True) for s in flow.stages if s.id in first]
    )
    assert (await orders_said(database, coarse))["stock"] == {"p": 2, "q": 1, "r": 3}


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_entries_of_one_moment_keep_the_stages_order_when_a_place_is_in_two_parts(
    dialect,
) -> None:
    # b is between the two stages of p, and is entered at the very moment c is. In the
    # stages' order that is a, b, c: out of p, through q for no time, and back in p. In the
    # places' order c would come before b, and the order would end in q.
    rows = orders_rows([{"id": 1, "a": "03-01", "b": "03-02", "c": "03-02"}])
    flow = orders_flow(dialect, {"p": ["a", "c"], "q": ["b"], "r": ["d"]})
    said = await orders_said(reading(rows, dialect), flow)
    assert list(flow.places) == ["p", "q", "r"]
    assert said["stock"] == {"p": 1}
    assert said["transitions"] == {"p > q": 1, "q > p": 1}
    assert (said["inflow"], said["outflow"]) == ({"p": 2, "q": 1}, {"p": 1, "q": 1})


# -- the worlds ------------------------------------------------------------------------


def summed(world: FlowWorld, by_stage: Mapping[str, Any]) -> Figure:
    """A figure by stage, added up by place."""
    found: Counter[str] = Counter()
    for stage, value in by_stage.items():
        found[place_in(world, stage)] += float(value or 0)
    return {place: value for place, value in found.items() if value}


@cache
def _place_of(name: str) -> dict[str, str]:
    return {stage: place for place, stages in PLACES[name].items() for stage in stages}


def place_in(world: FlowWorld, stage: str) -> str:
    return _place_of(world.name).get(stage, stage)


def across_and_inside(world: FlowWorld, moves: Mapping[str, Any]) -> tuple[Figure, Figure]:
    """Moves by stage: those between two places by both, and those within one by it."""
    across: Counter[str] = Counter()
    inside: Counter[str] = Counter()
    for move, made in moves.items():
        start, end = (place_in(world, stage) for stage in move.split(" > "))
        if start == end:
            inside[start] += made
        else:
            across[f"{start} > {end}"] += made
    return {k: v for k, v in across.items() if v}, dict(inside)


async def entries_of(database: Any, flow: Flow) -> list[dict[str, Any]]:
    """Every entry into a stage, as the stage view's own steps leave them."""
    query = SqlglotFlowCompiler().compile(flow).query("counted")
    steps, _, last = query.sql.rpartition("\nSELECT")
    assert "FROM tj_entries" in last
    sql = f"{steps} SELECT id, step, stage, moment FROM tj_entries"
    return [
        {str(name).lower(): value for name, value in row.items()}
        for row in await database.execute_query(sql, dict(query.values))
    ]


def read_in_python(
    world: FlowWorld, entries: list[dict[str, Any]], window: dict[str, str]
) -> tuple[Figure, Figure]:
    """The moves between places in a window and their median days, by the rule's own words."""
    given, ways = moments_of(window), {}
    for entry in sorted(entries, key=lambda e: (e["moment"], e["step"])):
        way = ways.setdefault(entry["id"], [])
        place = place_in(world, entry["stage"])
        if not way or way[-1][0] != place:
            way.append((place, entry["moment"]))
    took: dict[str, list[float]] = {}
    for way in ways.values():
        for (place, entered), (after, left) in zip(way, way[1:], strict=False):
            if given["from"] <= left < given["to"]:
                days = (left - entered).total_seconds() / 86400
                took.setdefault(f"{place} > {after}", []).append(days)
    return (
        {move: float(len(days)) for move, days in took.items()},
        {move: median(days) for move, days in took.items()},
    )


async def places_of_a_world(world: FlowWorld, database: Any, dialect: str) -> Counter[str]:
    """Hold a world's place view to its figures by hand and to the rule read in Python.

    At every moment and window of ``expected.yaml``. Returns how many of each it held.
    """
    flow = gathered(world.flow, PLACES[world.name], dialect=dialect)
    by_place = SqlglotFlowCompiler().compile(flow, by="place")
    by_stage = SqlglotFlowCompiler().compile(flow)
    expected, held = world.expected, Counter[str]()
    entries = await entries_of(database, flow)
    for (figure, of), query in by_place.queries.items():
        if figure == "undated":
            assert query == by_stage.query(figure, of)
            continue
        for when, given in moments_in(world, query).items():
            if figure == "late":  # a stage's: the same question
                assert query == by_stage.query(figure, of)
                rows = await database.execute_query(query.sql, query.bind(moments_of(given)))
                judged = {str(k).lower(): v for k, v in rows[0].items()}["judged"]
                assert judged == expected["late"][of]["within"]["gives"][when]["judged"]
                held[figure] += 1
                continue
            column = {"amount": "amount", "days": "days"}.get(figure, "objects")
            got = await told(database, query, column, **given)
            if figure == "counted":
                assert got == {"": expected["counted"]["gives"][when]}
            elif figure == "stock":
                assert got == summed(world, expected["stock"]["gives"][when])
            elif figure == "amount":
                if when in expected[of]["gives"]:
                    assert got == pytest.approx(summed(world, expected[of]["gives"][when]))
                    held["amount by hand"] += 1
                fine = by_stage.query(figure, of)
                assert got == pytest.approx(
                    summed(world, await told(database, fine, "amount", **given))
                )
                # And how many of those standing there have a part in it.
                assert await told(database, query, "objects", **given) == summed(
                    world, await told(database, fine, "objects", **given)
                )
            elif figure in ("inflow", "outflow"):
                _, inside = across_and_inside(world, expected["transitions"]["gives"][when])
                whole = summed(world, expected[figure]["gives"][when])
                less = {place: n - inside.get(place, 0) for place, n in whole.items()}
                assert got == {place: n for place, n in less.items() if n}
            elif figure == "transitions":
                across, _ = across_and_inside(world, expected["transitions"]["gives"][when])
                assert got == across == read_in_python(world, entries, given)[0]
            else:
                read = read_in_python(world, entries, given)[1]
                assert got == pytest.approx({k: v for k, v in read.items() if v}, abs=1e-6)
            held[figure] += 1
    return held


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", PLACES)
async def test_a_worlds_places_are_their_stages_added_up(name, dialect) -> None:
    world = load_world(name)
    held = await places_of_a_world(world, reading(world, dialect), dialect)
    assert held == {
        "counted": 3, "stock": 3, "amount": 3 * len(world.flow.measures),
        "inflow": 2, "outflow": 2, "transitions": 2, "days": 2, "late": 2,
        "amount by hand": sum(len(world.expected[of]["gives"]) for of in world.flow.measures),
    }  # fmt: skip


async def test_an_object_that_leaves_a_place_and_comes_back_enters_it_again() -> None:
    # LEAD-05 was lost in May and opened again in June.
    world = load_world("musteri")
    flow = gathered(world.flow, PLACES["musteri"])
    database = reading(world, "mysql")
    compiled = SqlglotFlowCompiler().compile(flow, by="place")
    window = world.expected["windows"]["june"]
    assert (await told(database, compiled.query("transitions"), "objects", **window))[
        "gone > lead"
    ] == 1
    # It and LEAD-09 and LEAD-11, which are new.
    assert (await told(database, compiled.query("inflow"), "objects", **window))["lead"] == 3


# -- a flow of today's states ----------------------------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_a_place_of_today_holds_what_its_stages_hold(dialect) -> None:
    world = load_world("tedarik")
    by_hand = world.expected["snapshots"]
    stages = by_hand["stock"]["gives"]
    flow = gathered(world.flows["work-orders"], {"shop": ["waiting", "running"]}, dialect=dialect)
    compiled = SqlglotFlowCompiler().compile(flow, by="place")
    database = reading(world, dialect)
    assert await told(database, compiled.query("stock"), "objects") == {
        "shop": stages["waiting"] + stages["running"],
        "finished": stages["finished"],
    }
    assert await told(database, compiled.query("counted"), "objects") == {
        "": by_hand["counted"]["gives"]
    }
    with pytest.raises(FlowSqlError, match="only today's state"):
        compiled.query("inflow")


async def test_what_stands_in_two_stages_of_one_place_today_is_in_the_place_once() -> None:
    world = load_world("tedarik")
    flow = world.flows["work-orders"]
    stages = [stage.model_dump(by_alias=True) for stage in flow.stages]
    # A second condition that holds for every one that is running.
    stages[0]["where"] = "state IN ('pending', 'ready', 'progress')"
    flow = gathered(changed(flow, stages=stages), {"shop": ["waiting", "running"]})
    database, stock = reading(world, "postgres"), world.expected["snapshots"]["stock"]["gives"]
    by_stage = SqlglotFlowCompiler().compile(flow).query("stock")
    in_both = await told(database, by_stage, "objects")
    assert in_both["waiting"] == stock["waiting"] + stock["running"]
    assert in_both["running"] == stock["running"] > 0
    by_place = SqlglotFlowCompiler().compile(flow, by="place").query("stock")
    assert (await told(database, by_place, "objects"))["shop"] == in_both["waiting"]


# -- the statements --------------------------------------------------------------------


def hashed(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def statements_of(compiled: Any, written: Callable[[str], str] = str) -> str:
    said = [[*name, written(query.sql)] for name, query in compiled.queries.items()]
    return hashed(json.dumps(said))


def by_their_old_names(sql: str) -> str:
    """A statement with ``tj_`` taken off the names of its steps, and off nothing else."""
    return re.sub(rf"\b({'|'.join(sorted(STEPS))})\b", lambda name: name[1][len("tj_") :], sql)


WORLD_FLOWS = [(world, name) for world in PLACES for name in load_world(world).flows]


@pytest.mark.parametrize(("world", "name"), WORLD_FLOWS)
def test_a_flow_with_no_place_is_what_it_was_to_the_letter(world, name) -> None:
    flow, before = load_world(world).flows[name], BEFORE[name]
    assert flow.definition == before["definition"]
    assert hashed(write_flow(flow)) == before["file"]
    for dialect in DIALECTS:
        said = changed(flow, dialect=dialect)
        compiled = SqlglotFlowCompiler().compile(said)
        assert statements_of(compiled) == STATEMENTS[name][f"figures.{dialect}"], dialect
        checks = SqlglotFlowCheckCompiler().compile(said)
        assert statements_of(checks) == STATEMENTS[name][f"checks.{dialect}"], dialect
        assert SqlglotFlowCompiler().compile(said, by="place") == compiled


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("world", "name"), WORLD_FLOWS)
def test_the_statements_differ_from_what_they_were_by_the_steps_names_alone(
    world, name, dialect
) -> None:
    flow = changed(load_world(world).flows[name], dialect=dialect)
    for kind, compiler in (
        ("figures", SqlglotFlowCompiler()),
        ("checks", SqlglotFlowCheckCompiler()),
    ):
        was = BEFORE[name][f"{kind}.{dialect}"]
        assert statements_of(compiler.compile(flow), by_their_old_names) == was, kind
        # A flow of today's states has figures with no step, which are as they were.
        steps = any("tj_" in query.sql for query in compiler.compile(flow).queries.values())
        assert (STATEMENTS[name][f"{kind}.{dialect}"] != was) == steps, kind


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("world", "name"), WORLD_FLOWS)
def test_saying_places_changes_no_statement_by_stage_no_check_and_nothing_it_reads(
    world, name, dialect
) -> None:
    flow = changed(load_world(world).flows[name], dialect=dialect)
    ids = [stage.id for stage in flow.stages]
    said = gathered(flow, {"somewhere": ids[:2]})
    assert SqlglotFlowCompiler().compile(said) == SqlglotFlowCompiler().compile(flow)
    assert SqlglotFlowCheckCompiler().compile(said) == SqlglotFlowCheckCompiler().compile(flow)
    by_place = SqlglotFlowCompiler().compile(said, by="place")
    assert by_place.touched == SqlglotFlowCompiler().compile(flow).touched
    assert by_place.queries.keys() == SqlglotFlowCompiler().compile(flow).queries.keys()


def steps_of(compiled: CompiledFlow, figure: Any, dialect: str) -> dict[str, str]:
    # Its moments as text: ":from" is a keyword to the parser.
    sql = re.sub(r":(\w+)", r"'\1'", compiled.query(figure).sql)
    tree = sqlglot.parse_one(sql, read=dialect)
    return {step.alias: step.this.sql(dialect=dialect) for step in tree.ctes}


@pytest.mark.parametrize("dialect", DIALECTS)
def test_the_place_view_is_the_stages_with_one_step_added(dialect) -> None:
    flow = gathered(load_world("tedarik").flow, PLACES["tedarik"], dialect=dialect)
    for figure in ("stock", "days"):
        fine = steps_of(SqlglotFlowCompiler().compile(flow), figure, dialect)
        placed = steps_of(SqlglotFlowCompiler().compile(flow, by="place"), figure, dialect)
        before = list(fine)
        at = before.index("tj_entries")
        assert list(placed) == [
            *before[:at], "tj_stage_entries", "tj_in_place", "tj_place_turns", *before[at:],
        ]  # fmt: skip
        assert placed["tj_stage_entries"] == fine["tj_entries"]
        for step in before:
            if step != "tj_entries":
                assert placed[step] == fine[step], step


@pytest.mark.parametrize("name", ["tj_in_place", "TJ_Stage_Entries", "tj_place_turns"])
def test_a_table_called_as_a_step_of_the_place_view_is_refused_in_either_view(name) -> None:
    # As every step's name is, whether the flow says a place or not: one rule, and no
    # definition that can be read one way and not the other.
    flow = changed(orders_flow("postgres"), objects__ord__table=name)
    for by in ("stage", "place"):
        with pytest.raises(FlowSqlError, match=f"'{name}' has the name of a step"):
            SqlglotFlowCompiler().compile(flow, by=by)
