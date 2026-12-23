"""The counting rules as SQL: each value of each setting, alone and two at once.

Held to figures worked out by hand before anything computed them, both committed in
``docs/plans/flows/spike/tuning/``: ``hand.yaml`` says which figures of the two worlds each
value changes and to what (no other may), ``together.yaml`` what two settings do to one
record. The integration tests put the same to a real PostgreSQL.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import sqlglot
import yaml
from sqlglot import exp

from tests.flows.adapters.test_flow_decisions import deliveries
from tests.flows.adapters.test_same_day import (
    CASES,
    PATHS,
    RECORDS,
    Rows,
    Told,
    alone,
    anyhow,
    follows_the_paths,
    holds_to_the_rules,
    records,
)
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.domain.test_rules import OTHERWISE, PRESETS
from tests.flows.support import (
    BindingDuckDb,
    FlowWorld,
    ask,
    load_world,
    money,
    report_on,
    speaking,
)
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import CompiledFlow

TUNING = Path(__file__).parents[3] / "docs" / "plans" / "flows" / "spike" / "tuning"
HAND: dict[str, Any] = yaml.safe_load((TUNING / "hand.yaml").read_text(encoding="utf-8"))
TOGETHER: dict[str, Any] = yaml.safe_load((TUNING / "together.yaml").read_text(encoding="utf-8"))
WORLD_FLOWS = ("tedarik", "musteri")
#: A figure of a world by its name and moment ("stock.as_of"), then by stage or move.
Figures = dict[str, dict[str, Decimal]]

ELAPSED = "CAST(left_at AS DATE) - CAST(entered AS DATE)"


class Reading(BindingDuckDb):
    """DuckDB reading any of the four dialects, with Oracle's DATE keeping its time of day."""

    def bound(self, query: str, params: dict[str, Any] | None) -> tuple[str, list[Any]]:
        sql, values = _read(self.dialect, query, tuple(params or ()))
        return sql, [(params or {})[name] for name in values]


@cache
def _read(dialect: str, query: str, names: tuple[str, ...]) -> tuple[str, list[str]]:
    # A name in the place of its value: the text is translated once, whatever is asked of it.
    sql, values = BindingDuckDb(dialect).bound(query, {name: name for name in names})
    if dialect == "oracle" and "PERCENTILE_CONT" in query.upper():
        assert ELAPSED in sql
        sql = sql.replace(ELAPSED, "EPOCH(left_at - entered) / 86400")
    return sql, values


def reading(rows: Any, dialect: str, *statements: str) -> Reading:
    database = Reading.holding(rows)
    for statement in statements:
        database._run(statement)
    speaking(database, dialect)
    return database


def ruled(flow: Flow, dialect: str | None = None, **rules: Any) -> Flow:
    return changed(flow, dialect=dialect or flow.dialect, rules=rules)


# -- the figures of the worlds, by hand.yaml -------------------------------------------


async def figures_of(world: FlowWorld, flow: Flow, database: Any) -> Figures:
    """Every figure of the trial's set that is not zero."""
    found: Figures = {}
    for (figure, of), query in SqlglotFlowCompiler().compile(flow).queries.items():
        if figure == "undated":
            continue
        whens = (
            {name: {"at": at} for name, at in world.expected["moments"].items()}
            if query.moments == ("at",)
            else world.expected["windows"]
        )
        for when, given in whens.items():
            told = await ask(database, query, **given)
            said = {name: value for name, value in told.items() if value}
            if said:
                found[".".join(part for part in (figure, of, when) if part)] = said
    return found


def differences(before: Figures, after: Figures) -> Figures:
    """What ``after`` says otherwise, a figure that is no longer there as 0."""
    found: Figures = {}
    for key in sorted(before.keys() | after.keys()):
        was, now = before.get(key, {}), after.get(key, {})
        for name in was.keys() | now.keys():
            if was.get(name) != now.get(name):
                found.setdefault(key, {})[name] = now.get(name, money(0))
    return found


def by_hand(changes: Mapping[str, Mapping[str, Any]]) -> Figures:
    return {key: {n: money(v) for n, v in names.items()} for key, names in changes.items()}


def _cases() -> list[tuple[str, Any, str, str | None, dict[str, Any]]]:
    """Each approved value in each world: the setting, the value, the world, the row that
    changes the world, and the figures that then differ from the untouched world's."""
    cases = []
    for name, values in HAND.items():
        for value, worlds in values.items():
            if name == "re_entry" or value in ("undivided", "apart"):
                continue
            for world, hand in worlds.items():
                changes = hand.get("changes", hand) if hand else {}
                rule = int(value) if name == "grace_days" else value
                cases.append((name, rule, world, hand.get("with"), changes))
    return cases


ALONE = _cases()
_untouched: dict[tuple[str, str], Figures] = {}


async def untouched(world: FlowWorld, dialect: str) -> Figures:
    """What the world says with no rule and none of its rows changed."""
    key = world.name, dialect
    if key not in _untouched:
        flow = changed(world.flow, dialect=dialect)
        _untouched[key] = await figures_of(world, flow, reading(world, dialect))
    return _untouched[key]


def test_every_approved_value_has_figures_by_hand_and_those_left_out_are_not_among_them() -> None:
    assert {(name, value) for name, value, *_ in ALONE} == {
        ("entry", "last"), ("backdated", "kept"), ("days", "calendar"), ("due_day", "start"),
        ("due_day", "end"), ("grace_days", 2), ("grace_days", 5), ("shared", "equal"),
    }  # fmt: skip
    assert {name for name, *_ in ALONE} == set(OTHERWISE)


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", WORLD_FLOWS)
async def test_the_figures_that_are_compared_are_all_of_them_and_the_same_in_every_text(
    name, dialect
) -> None:
    world = load_world(name)
    before = await untouched(world, dialect)
    # As many as the trial had (evidence/tuning-trial.txt).
    assert sum(map(len, before.values())) == {"tedarik": 87, "musteri": 96}[name]
    assert before == await untouched(world, world.dialect)


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("setting", "value", "name", "row", "changes"), ALONE)
async def test_a_value_changes_the_figures_worked_out_by_hand_and_no_other(
    setting, value, name, row, changes, dialect
) -> None:
    world = load_world(name)
    database = reading(world, world.dialect, *([row] if row else []))
    speaking(database, dialect)
    after = await figures_of(world, ruled(world.flow, dialect, **{setting: value}), database)
    assert differences(await untouched(world, dialect), after) == by_hand(changes)


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("value", ["by_line", "equal"])
async def test_two_leads_of_one_invoice_standing_apart(value, dialect) -> None:
    world, apart = load_world("musteri"), HAND["shared"]["apart"]
    database = reading(world, world.dialect, apart["with"])
    speaking(database, dialect)
    query = SqlglotFlowCompiler().compile(ruled(world.flow, dialect, shared=value))
    at = world.expected["moments"]["as_of"]
    billed = await ask(database, query.query("amount", "billed"), at=at)
    assert billed == {s: money(v) for s, v in apart["billed_as_of"][value].items()}


@pytest.mark.parametrize(
    "rules", [{"re_entry": v} for v in HAND["re_entry"]] + [{"shared": "undivided"}]
)
def test_what_was_tried_and_left_out_is_refused(rules) -> None:
    with pytest.raises(ValueError, match=r"by_line \(|by_line, equal"):
        ruled(load_world("musteri").flow, **rules)


def union(preset: str, world: str) -> Figures:
    """The hand figures of each of a preset's values, together."""
    wanted: Figures = {}
    for name, value in PRESETS[preset].items():
        hand = HAND[name][str(value)].get(world, {})
        if "with" not in hand:  # one shown only on a changed world changes nothing here
            for key, names in by_hand(hand).items():
                wanted.setdefault(key, {}).update(names)
    return wanted


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", WORLD_FLOWS)
@pytest.mark.parametrize("preset", PRESETS)
async def test_a_preset_gives_what_its_values_give(preset, name, dialect) -> None:
    world = load_world(name)
    flow = changed(world.flow, dialect=dialect, preset=preset).resolved(PRESETS[preset])
    after = await figures_of(world, flow, reading(world, dialect))
    found = differences(await untouched(world, dialect), after)
    assert found == union(preset, name)
    # As many as the trial found to differ.
    assert (
        sum(map(len, found.values()))
        == {
            "uretim": {"tedarik": 21, "musteri": 0},
            "perakende": {"tedarik": 1, "musteri": 6},
            "hizmet": {"tedarik": 2, "musteri": 1},
        }[preset][name]
    )


# -- two settings on one record, by together.yaml --------------------------------------


def _chain(name: str, column: str) -> dict[str, Any]:
    return {"id": name, "object": name, "kind": "chain", "at": column}


#: An order, its shipments and payments, and two places a due date may be written in.
SENT = Flow.model_validate(
    {
        "format": "truejoin-flow/0",
        "name": "sent",
        "dialect": "postgres",
        "follows": "order",
        "objects": {
            "order": {"table": "orders", "key": "id"},
            **{
                name: {"table": name, "key": "id", "via": [[f"{name}_of_order"]]}
                for name in ("shipped", "paid", "asked", "promised")
            },
        },
        "links": {
            f"{name}_of_order": {"from": name, "to": "order", "match": {"order_id": "id"}}
            for name in ("shipped", "paid", "asked", "promised")
        },
        "stages": [
            {"id": "placed", "object": "order", "kind": "milestones", "at": "placed_on"},
            _chain("shipped", "said_on"),
            _chain("paid", "said_on"),
        ],
        "late": [
            {
                "stage": "paid",
                "after": [
                    {"object": "asked", "column": "said_on"},
                    {"object": "promised", "column": "said_on"},
                ],
            }
        ],
    }
)


def sent(case: Mapping[str, Any]) -> Rows:
    """One order, as a case of ``together.yaml`` writes it."""
    first, second = [*case.get("due", []), [], []][:2]
    paid = [case["paid"]] if "paid" in case else []
    documents = {"shipped": case.get("shipped", []), "paid": paid}
    documents |= {"asked": first, "promised": second}
    statements = ["CREATE TABLE orders (id INTEGER, placed_on TIMESTAMP)"]
    placed = f"'{case['placed']}'" if "placed" in case else "NULL"
    statements.append(f"INSERT INTO orders VALUES (1, {placed})")
    for table, moments in documents.items():
        statements.append(f"CREATE TABLE {table} (id INTEGER, order_id INTEGER, said_on TIMESTAMP)")
        statements += [
            f"INSERT INTO {table} VALUES ({number}, 1, '{moment}')"
            for number, moment in enumerate(moments, 1)
        ]
    return Rows(tuple(statements), ("orders", *documents))


def told_by(database: Any, dialect: str = "postgres", **rules: Any) -> Told:
    return Told(database, ruled(SENT, dialect, **rules))


def to_four_places(days: Mapping[str, float]) -> dict[str, float]:
    place = Decimal("0.0001")
    return {
        move: float(Decimal(str(found)).quantize(place, rounding=ROUND_HALF_UP))
        for move, found in days.items()
    }


WAYS = [
    (name, *settings.split(", ")) for name, c in TOGETHER["ways"].items() for settings in c["gives"]
]
LATE = [
    (name, *settings.split(", ")) for name, c in TOGETHER["late"].items() for settings in c["late"]
]


async def goes_the_way(database: Any, name: str, entry: str, backdated: str, dialect: str) -> None:
    said = TOGETHER["ways"][name]["gives"][f"{entry}, {backdated}"]
    told = told_by(database, dialect, entry=entry, backdated=backdated)
    await follows_the_paths(told, [said["path"]])
    assert to_four_places(await told("days")) == said["days"]
    backwards = {stage: n for stage, (_, n) in (await told.order_holds()).items() if n}
    assert backwards == said["backwards"]


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("name", "entry", "backdated"), WAYS)
async def test_which_document_and_what_is_dropped_on_one_record(
    name, entry, backdated, dialect
) -> None:
    database = reading(sent(TOGETHER["ways"][name]), dialect)
    await goes_the_way(database, name, entry, backdated, dialect)


async def is_late(database: Any, name: str, due_day: str, grace: str, dialect: str) -> None:
    told = told_by(database, dialect, due_day=due_day, grace_days=int(grace))
    by_hand = TOGETHER["late"][name]["late"][f"{due_day}, {grace}"]
    assert await told("late", "paid") == {"late_share": float(by_hand), "judged": 1, "undated": 0}


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("name", "due_day", "grace"), LATE)
async def test_the_end_of_the_day_and_the_days_of_grace_on_one_entry(
    name, due_day, grace, dialect
) -> None:
    await is_late(reading(sent(TOGETHER["late"][name]), dialect), name, due_day, grace, dialect)


async def takes_the_days(database: Any, name: str, days: str, dialect: str) -> None:
    told = told_by(database, dialect, days=days)
    assert to_four_places(await told("days")) == TOGETHER["calendar"][name][days]


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("days", ["elapsed", "calendar"])
@pytest.mark.parametrize("name", TOGETHER["calendar"])
async def test_the_days_of_a_move_by_the_clock_and_by_the_calendar(name, days, dialect) -> None:
    database = reading(sent(TOGETHER["calendar"][name]), dialect)
    await takes_the_days(database, name, days, dialect)


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_the_median_of_a_calendars_days_is_one_of_them_or_between_two(dialect) -> None:
    # 1, 1, 0 and 3 days by the calendar: 1. By the clock 0.08, 0.08, 0.33 and 3: 0.21.
    placed = ("2026-06-03 23:00", "2026-06-03 23:00", "2026-06-03 09:00", "2026-06-01 09:00")
    shipped = ("2026-06-04 01:00", "2026-06-04 01:00", "2026-06-03 17:00", "2026-06-04 09:00")
    rows = sent({})
    statements = [s for s in rows.statements if "INSERT" not in s]
    for number, (one, other) in enumerate(zip(placed, shipped, strict=True), 1):
        statements.append(f"INSERT INTO orders VALUES ({number}, '{one}')")
        statements.append(f"INSERT INTO shipped VALUES ({number}, {number}, '{other}')")
    database = reading(replace(rows, statements=tuple(statements)), dialect)
    assert await told_by(database, dialect, days="calendar")("days") == {"placed > shipped": 1}
    elapsed = to_four_places(await told_by(database, dialect)("days"))
    assert elapsed == {"placed > shipped": 0.2083}


# -- how a document is divided ---------------------------------------------------------

_LINES = {"from": {"of": "id"}, "to": {"leads_to": "id"}, "share": "amount"}
#: A payment pays invoices and an invoice bills orders, both by a table of lines.
PAID = Flow.model_validate(
    {
        "format": "truejoin-flow/0",
        "name": "paid",
        "dialect": "postgres",
        "follows": "order",
        "objects": {
            "order": {"table": "orders", "key": "id", "counts": [{"expr": "state = 'ok'"}]},
            "invoice": {"table": "invoice", "key": "id", "via": [["bills"]]},
            "payment": {"table": "payment", "key": "id", "via": [["pays", "bills"]]},
        },
        "links": {
            "bills": {"from": "invoice", "to": "order", "through": {"table": "billed", **_LINES}},
            "pays": {"from": "payment", "to": "invoice", "through": {"table": "paid", **_LINES}},
        },
        "stages": [{"id": "placed", "object": "order", "kind": "milestones", "at": "placed_on"}],
        "measures": {
            "it": {
                "object": "payment",
                "expr": "amount",
                "at": [{"object": "payment", "column": "paid_on"}],
            }
        },
    }
)


def paid(case: Mapping[str, Any]) -> Rows:
    lines = {"paid": [("p", *line) for line in case["pays"]]}
    lines["billed"] = [(of, *line) for of, several in case["bills"].items() for line in several]
    orders = sorted({to for _, to, _ in lines["billed"] if to})
    gone = case.get("cancelled", [])
    states = [f"('{o}', '{'no' if o in gone else 'ok'}', '2026-06-01 09:00')" for o in orders]
    invoices = [f"('{name}')" for name in case["bills"]]
    statements = [
        "CREATE TABLE orders (id VARCHAR(8), state VARCHAR(8), placed_on TIMESTAMP)",
        f"INSERT INTO orders VALUES {', '.join(states)}",
        "CREATE TABLE invoice (id VARCHAR(8))",
        f"INSERT INTO invoice VALUES {', '.join(invoices)}",
        "CREATE TABLE payment (id VARCHAR(8), amount INTEGER, paid_on TIMESTAMP)",
        f"INSERT INTO payment VALUES ('p', {case['payment']}, '2026-06-02 09:00')",
    ]
    for table, rows in lines.items():
        said = [f"('{of}', {f"'{to}'" if to else 'NULL'}, {share})" for of, to, share in rows]
        statements.append(
            f"CREATE TABLE {table} (of VARCHAR(8), leads_to VARCHAR(8), amount INTEGER)"
        )
        statements.append(f"INSERT INTO {table} VALUES {', '.join(said)}")
    return Rows(tuple(statements), ("orders", "invoice", "payment", "paid", "billed"))


async def part_of_each(database: Any, flow: Flow, column: str, names: list[str]) -> dict[str, Any]:
    """What each followed object is given: the amount with that one alone counting."""
    followed = flow.objects[flow.follows]
    counts = [*(c.model_dump() for c in followed.counts), {"expr": f"{column} = '\u00a7'"}]
    query = (
        SqlglotFlowCompiler()
        .compile(changed(flow, **{f"objects__{flow.follows}__counts": counts}))
        .query("amount", "it")
    )
    given: dict[str, Any] = {}
    for name in names:
        one = replace(query, sql=query.sql.replace("\u00a7", name))
        for value in (await ask(database, one, at="2027-01-01")).values():
            given[name] = value
    return given


async def divides(database: Any, name: str, shared: str, dialect: str) -> None:
    said = TOGETHER["shared"][name]
    flow = ruled(PAID, dialect, shared=shared)
    given = await part_of_each(database, flow, "id", ["o1", "o2", "o3"])
    assert given == {order: money(value) for order, value in said[shared].items()}


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("shared", ["by_line", "equal"])
@pytest.mark.parametrize("name", TOGETHER["shared"])
async def test_a_payment_is_divided_along_two_shared_steps(name, shared, dialect) -> None:
    await divides(reading(paid(TOGETHER["shared"][name]), dialect), name, shared, dialect)


ORDERS = [f"P{number:03}" for number in range(1, 13)]


async def divides_by_match(database: Any, name: str, shared: str, dialect: str) -> None:
    flow = ruled(deliveries(load_world("tedarik").flow), dialect, shared=shared)
    given = await part_of_each(database, flow, "name", ORDERS)
    said = TOGETHER["shared_by_match"][name][shared]
    assert given == {order: money(value) for order, value in said.items()}


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("shared", ["by_line", "equal"])
@pytest.mark.parametrize("name", TOGETHER["shared_by_match"])
async def test_a_link_by_match_is_divided_among_the_rows_that_name_the_record(
    name, shared, dialect
) -> None:
    row = TOGETHER["shared_by_match"][name].get("with")
    database = reading(load_world("tedarik"), "postgres", *([row] if row else []))
    speaking(database, dialect)
    await divides_by_match(database, name, shared, dialect)


# -- where a setting has no meaning ----------------------------------------------------


def statements_of(flow: Flow) -> dict[Any, str]:
    figures = SqlglotFlowCompiler().compile(flow).queries
    checks = SqlglotFlowCheckCompiler().compile(flow).queries
    return {key: query.sql for key, query in [*figures.items(), *checks.items()]}


async def test_the_last_document_says_nothing_to_a_log_or_to_the_records_own_date() -> None:
    # A stage read from a log is entered at every row that says so, first and last alike, and a
    # date of the followed object's own row is one value.
    told = Told(reading(records(CASES), "postgres"), ruled(alone("quoted_and_lost_one_day")))
    for name, path in PATHS.items():
        told = Told(told.database, ruled(alone(name), entry="last"))
        await follows_the_paths(told, [path])
    made = anyhow(seed=1)
    told = Told(reading(records(made), "postgres"), ruled(RECORDS, entry="last"))
    await holds_to_the_rules(told, made)


@pytest.mark.parametrize("dialect", DIALECTS)
def test_no_setting_says_anything_to_a_flow_of_todays_states(dialect) -> None:
    today = load_world("tedarik").flows["work-orders"]
    assert statements_of(ruled(today, dialect, **OTHERWISE)) == statements_of(
        changed(today, dialect=dialect)
    )


# -- the checks ------------------------------------------------------------------------


async def _checked(case: Mapping[str, Any], **rules: Any) -> Any:
    database = reading(sent(case), "postgres")
    return await FlowChecker(SqlglotFlowCheckCompiler()).check(
        ruled(SENT, **rules), database, at=datetime(2026, 7, 1), offset_minutes=0
    )


async def test_order_holds_stops_nothing_that_is_kept_and_says_how_much_goes_backwards() -> None:
    case = TOGETHER["ways"]["everything_out_of_order"]
    dropped = (await _checked(case)).of("order_holds", "placed")
    assert (dropped.outcome, dropped.detail) == ("stop", {"entries": 1, "dropped": 1})
    kept = (await _checked(case, backdated="kept")).of("order_holds", "placed")
    assert (kept.outcome, kept.detail) == ("info", {"entries": 1, "kept": 1})
    assert "came after a further stage" in kept.message and "backdated: kept" in kept.message
    assert "not counted" not in kept.message
    # Where nothing goes backwards the order does hold, and it was looked at.
    paid = (await _checked(case, backdated="kept")).of("order_holds", "paid")
    assert paid.outcome == "pass" and "No date goes backwards" in paid.message


async def test_the_check_of_the_supply_world_counts_the_order_entered_late() -> None:
    world = load_world("tedarik")
    flow = ruled(world.flow, backdated="kept")
    report = await report_on(world, flow, reading(world, "postgres"))
    found = {r.subject: r.detail.get("kept") for r in report.results if r.name == "order_holds"}
    assert {stage: n for stage, n in found.items() if n} == {"approved": 1}  # P008
    assert not report.stops


async def test_a_link_with_no_share_is_no_warning_where_the_rules_say_equal() -> None:
    world = load_world("musteri")
    data = world.flow.model_dump(by_alias=True)
    data["links"]["invoice_of_order"]["through"]["share"] = None
    flow, database = Flow.model_validate(data), reading(world, "mysql")
    said = (await report_on(world, flow, database)).of("link_fans", "invoice_of_order")
    assert said.outcome == "warn" and "no share says" in said.message
    said = (await report_on(world, ruled(flow, shared="equal"), database)).of(
        "link_fans", "invoice_of_order"
    )
    assert said.outcome == "info" and "no share says" not in said.message


async def test_what_is_nobodys_is_told_as_it_is_divided() -> None:
    case = TOGETHER["shared"]["one_leads_to_an_order_that_does_not_count"]
    for shared, nobodys in (("by_line", "150"), ("equal", "300")):
        report = await FlowChecker(SqlglotFlowCheckCompiler()).check(
            ruled(PAID, shared=shared), reading(paid(case), "postgres"),
            at=datetime(2026, 7, 1), offset_minutes=0,
        )  # fmt: skip
        detail = report.of("nobodys", "it").detail
        assert (detail["nobodys"], detail["whole"]) == (nobodys, "1200")


# -- what is read, and the text --------------------------------------------------------

SINGLE = [{name: value} for name, value in OTHERWISE.items()]


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("rules", [*SINGLE, OTHERWISE], ids=lambda r: "+".join(r))
@pytest.mark.parametrize("name", WORLD_FLOWS)
def test_no_setting_reads_another_column_or_asks_another_question(name, rules, dialect) -> None:
    # A statement that read another table would not be handed out (``reads_only``), and the
    # compiler would raise here.
    before, texts, names = _written(name, dialect)
    after, others, other_names = _written(name, dialect, tuple(rules.items()))
    assert after.touched == before.touched
    assert list(after.queries) == list(before.queries)
    assert others.keys() == texts.keys()
    assert other_names <= names
    for (figure, of), query in after.queries.items():
        was = before.query(figure, of)
        assert (query.columns, query.moments, query.values) == (
            was.columns, was.moments, was.values,
        )  # fmt: skip


@cache
def _written(
    name: str, dialect: str, rules: tuple[tuple[str, Any], ...] = ()
) -> tuple[CompiledFlow, dict[Any, str], set[str]]:
    flow = ruled(load_world(name).flow, dialect, **dict(rules))
    texts = statements_of(flow)
    return SqlglotFlowCompiler().compile(flow), texts, _reported(texts, dialect)


def _reported(statements: Mapping[Any, str], dialect: str) -> set[str]:
    """The names a statement quotes: tables, and columns the database reports."""
    bound = (re.sub(r"(?<![:\w]):\w+", "0", sql) for sql in statements.values())
    return {
        name.name
        for sql in bound
        for name in sqlglot.parse_one(sql, dialect=dialect).find_all(exp.Identifier)
        if name.quoted
    }


def said(dialect: str, figure: str, of: str | None = None, **rules: Any) -> str:
    flow = ruled(PAID if of == "it" else SENT, dialect, **rules)
    return " ".join(SqlglotFlowCompiler().compile(flow).query(figure, of).sql.split())


def test_the_last_document_is_the_greatest_moment_and_its_day() -> None:
    for dialect in DIALECTS:
        text = said(dialect, "stock", entry="last")
        assert "MAX(moment) AS moment" in text and "MIN(moment)" not in text


def test_a_calendar_day_is_the_midnight_of_each_end() -> None:
    day = {
        "postgres": "CAST(CAST(v.left_at AS DATE) AS TIMESTAMP) AS left_at",
        "mysql": "CAST(CAST(v.left_at AS DATE) AS DATETIME(6)) AS left_at",
        "tsql": "CAST(CAST(v.left_at AS DATE) AS DATETIME2) AS left_at",
        "oracle": "CAST(TRUNC(v.left_at) AS TIMESTAMP) AS left_at",
    }
    for dialect, text in day.items():
        assert text in said(dialect, "days", days="calendar")
        assert text.replace("v.left_at", "v.entered").replace("left_at", "entered") in said(
            dialect, "days", days="calendar"
        )


def deadlines(dialect: str, **rules: Any) -> str:
    """What is made of a due date, as it is written."""
    text = said(dialect, "late", "paid", **rules)
    found = re.search(r"deadlines AS \( SELECT .*?turn, (.*?) AS due FROM limits \)", text)
    assert found is not None
    return found[1]


def test_the_end_of_a_day_is_the_last_moment_each_engine_keeps_in_it() -> None:
    end = {
        "postgres": "THEN due + INTERVAL '23:59:59.999999' ELSE due END",
        "mysql": "THEN due + INTERVAL '86399999999' MICROSECOND ELSE due END",
        "tsql": "THEN DATEADD(NANOSECOND, 999999900, DATEADD(SECOND, 86399, due)) ELSE due END",
        "oracle": "THEN due + NUMTODSINTERVAL(86399.999999, 'SECOND') ELSE due END",
    }
    for dialect, text in end.items():
        assert deadlines(dialect, due_day="end").endswith(text)


def test_the_days_of_grace_are_added_as_each_engine_adds_days() -> None:
    later = {
        "postgres": "CASE WHEN EXTRACT(YEAR FROM due) < 9999 THEN due + INTERVAL '2 DAYS' ELSE due END",
        "mysql": "CASE WHEN YEAR(due) < 9999 THEN due + INTERVAL '2' DAY ELSE due END",
        "tsql": "CASE WHEN YEAR(due) < 9999 THEN DATEADD(DAY, 2, due) ELSE due END",
        "oracle": "CASE WHEN EXTRACT(YEAR FROM due) < 9999 "
        "THEN due + NUMTODSINTERVAL(2, 'DAY') ELSE due END",
    }  # fmt: skip
    for dialect, text in later.items():
        assert deadlines(dialect, grace_days=2) == text


# Not T-SQL's: DuckDB counts in nanoseconds where it does, and those end in 2262.
@pytest.mark.parametrize("dialect", ["postgres", "mysql", "oracle"])
async def test_a_due_date_at_the_end_of_time_is_met_and_never_passed_over(dialect) -> None:
    # Some write "no due date" so. A day later is an error on two of the engines and nothing on
    # MySQL, where the entry would be left out as undated. DuckDB can say it, so the text is
    # what the two tests above hold; this holds the figure.
    database = reading(sent({"paid": "2026-06-05 10:00", "due": [["9999-12-31"]]}), dialect)
    told = told_by(database, dialect, due_day="end", grace_days=365)
    assert await told("late", "paid") == {"late_share": 0, "judged": 1, "undated": 0}


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_the_last_second_of_the_due_day_is_in_it_and_midnight_is_not(dialect) -> None:
    for paid_at, late in (("2026-06-03 23:59:59.999999", 0), ("2026-06-04 00:00", 1)):
        database = reading(sent({"paid": paid_at, "due": [["2026-06-03"]]}), dialect)
        told = told_by(database, dialect, due_day="end")
        assert (await told("late", "paid"))["late_share"] == late


@pytest.mark.parametrize("dialect", DIALECTS)
def test_an_equal_part_is_of_the_different_records_and_asks_no_share(dialect) -> None:
    text = said(dialect, "amount", "it", shared="equal")
    assert text.count("/ COUNT(*) OVER (PARTITION BY ") == text.count(" GROUP BY l.") == 2
    assert "NULLIF" not in text and "SUM(CAST" not in text


def test_an_unresolved_preset_is_not_compiled() -> None:
    with pytest.raises(ValueError, match="has not been looked up"):
        SqlglotFlowCompiler().compile(changed(SENT, preset="uretim"))
