"""Stages entered on one day, and log rows that say the same stage again.

Held to ``docs/plans/flows/spike/sameday/hand.yaml``, worked out by hand before any way of
counting was tried, to three scenes of the review that found it, and to the rules read once
more in plain Python (``by_the_rules``), over entries nobody chose. The integration tests
put the same rows to a real PostgreSQL.
"""

from __future__ import annotations

import random
import shutil
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import EVER, FIXTURES, BindingDuckDb, Served, moments_of, speaking
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.domain.flows.flow import Flow

HAND: dict[str, Any] = yaml.safe_load(
    (
        Path(__file__).parents[3] / "docs" / "plans" / "flows" / "spike" / "sameday" / "hand.yaml"
    ).read_text(encoding="utf-8")
)
#: The stages of ``hand.yaml`` in the definition's order, and what each is read from.
READ_FROM = {
    "new": "a time", "open": "the log", "quoted": "a day", "ordered": "a day",
    "invoiced": "a day", "paid": "a day", "lost": "the log",
}  # fmt: skip
STEP = {stage: step for step, stage in enumerate(READ_FROM)}
#: What each record entered, and when: one moment, or several of a log.
Entries = Mapping[str, str | Sequence[str]]
CASES: dict[str, Entries] = {
    **{name: case["entries"] for name, case in HAND["cases"].items()},
    "unchanged_rows": HAND["unchanged_rows"]["entries"],
}
PATHS: dict[str, list[str]] = {
    **{name: case["path"] for name, case in HAND["cases"].items()},
    "unchanged_rows": HAND["unchanged_rows"]["path"],
}


@dataclass(frozen=True)
class Rows:
    """Some tables and what is in them, written for PostgreSQL and held as a world is."""

    statements: tuple[str, ...]
    tables: tuple[str, ...]
    dialect: str = "postgres"


def _logged(name: str, key: str) -> dict[str, Any]:
    return {
        "table": f"{name}_log", "of": name, "match": {f"{name}_id": key},
        "at": "changed_at", "old": "was", "new": "became",
    }  # fmt: skip


RECORDS = Flow.model_validate(
    {
        "format": "truejoin-flow/0",
        "name": "records",
        "dialect": "postgres",
        "follows": "record",
        "objects": {"record": {"table": "record", "key": "id"}},
        "logs": {"changes": _logged("record", "id")},
        "stages": [
            {"id": stage, "object": "record", "kind": "history", "log": "changes", "becomes": stage}
            if source == "the log"
            else {"id": stage, "object": "record", "kind": "milestones", "at": f"{stage}_at"}
            for stage, source in READ_FROM.items()
        ],
        "late": [{"stage": "quoted", "after": [{"object": "record", "column": "due"}]}],
    }
)


def records(entered: Mapping[str, Entries], due: str | None = None) -> Rows:
    """A record for each of ``entered``: its dates in its own row, the rest in its log."""
    kinds = {"a time": "TIMESTAMP", "a day": "DATE"}
    dated = {stage: kinds[source] for stage, source in READ_FROM.items() if source in kinds}
    columns = "".join(f", {stage}_at {kind}" for stage, kind in dated.items())
    statements = [
        f"CREATE TABLE record (id VARCHAR(64) PRIMARY KEY{columns}, due DATE)",
        "CREATE TABLE record_log (record_id VARCHAR(64), changed_at TIMESTAMP, "
        "was VARCHAR(16), became VARCHAR(16))",
    ]

    def text(value: Any) -> str:
        return "NULL" if value is None else f"'{value}'"

    for name, entries in entered.items():
        values = [name, *(entries.get(stage) for stage in dated), due]
        statements.append(f"INSERT INTO record VALUES ({', '.join(map(text, values))})")
        said = [(m, s) for s in entries if s not in dated for m in _several(entries[s])]
        was = None
        for moment, stage in sorted(said):
            row = ", ".join(map(text, (name, moment, was, stage)))
            statements.append(f"INSERT INTO record_log VALUES ({row})")
            was = stage
    return Rows(tuple(statements), ("record", "record_log"))


def _several(moments: str | Sequence[str]) -> Sequence[str]:
    return [moments] if isinstance(moments, str) else moments


class Told:
    """What a flow says of a database: a figure's rows by name, zeros and all."""

    def __init__(self, database: Any, flow: Flow) -> None:
        self.database, self.flow = database, flow
        self.compiled = SqlglotFlowCompiler().compile(flow)

    @classmethod
    def of(cls, rows: Rows, flow: Flow, dialect: str = "postgres") -> Told:
        database = speaking(BindingDuckDb.holding(rows), dialect)
        return cls(database, changed(flow, dialect=dialect))

    async def __call__(self, figure: str, of: str | None = None, **moments: str) -> dict[str, Any]:
        query = self.compiled.query(figure, of)
        given = moments or (EVER if "from" in query.moments else {"at": EVER["to"]})
        rows = await self.database.execute_query(query.sql, query.bind(moments_of(given)))
        if of is not None:
            (row,) = rows
            return {str(k).lower(): None if v is None else float(v) for k, v in row.items()}
        told = [list(row.values()) for row in rows]
        return {" > ".join(names): float(value) for *names, value in told}

    async def order_holds(self) -> dict[str, tuple[int, int]]:
        """Each dated stage's entries, and those left out for a further one."""
        query = SqlglotFlowCheckCompiler().compile(self.flow).queries["order_holds", None]
        rows = await self.database.execute_query(query.sql, query.bind())
        return {stage: (entries, dropped) for stage, entries, dropped in (r.values() for r in rows)}


def moves(path: Sequence[str]) -> list[str]:
    return [f"{a} > {b}" for a, b in zip(path, path[1:], strict=False)]


async def follows_the_paths(told: Told, paths: Iterable[Sequence[str]]) -> None:
    """Every figure of the paths: what entered, went from where to where and stands where."""
    paths = list(paths)
    assert await told("inflow") == Counter(stage for path in paths for stage in path)
    assert await told("transitions") == Counter(move for path in paths for move in moves(path))
    assert await told("stock") == Counter(path[-1] for path in paths)


def alone(name: str) -> Flow:
    """``RECORDS`` with one record counting."""
    return changed(RECORDS, objects__record__counts=[{"expr": f"id = '{name}'"}])


# -- the cases worked out by hand ------------------------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", CASES)
async def test_a_record_goes_the_way_worked_out_by_hand(name, dialect) -> None:
    told = Told.of(records(CASES), alone(name), dialect)
    await follows_the_paths(told, [PATHS[name]])


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_rows_that_say_the_same_stage_again_are_one_stay(dialect) -> None:
    told, by_hand = (
        Told.of(records(CASES), alone("unchanged_rows"), dialect),
        HAND["unchanged_rows"],
    )
    assert (await told("inflow"))["open"] == by_hand["entered_open"]
    assert (await told("days"))["open > lost"] == float(by_hand["days_open"])


# -- what the review found -------------------------------------------------------------

ORDERS = Flow.model_validate(
    {
        "format": "truejoin-flow/0",
        "name": "orders",
        "dialect": "postgres",
        "follows": "orders",
        "objects": {"orders": {"table": "orders", "key": "id"}},
        "stages": [
            {"id": "placed", "object": "orders", "kind": "milestones", "at": "ordered_on"},
            {"id": "shipped", "object": "orders", "kind": "milestones", "at": "shipped_on"},
        ],
    }
)


def orders(kind: str, *rows: tuple[str, str | None]) -> Rows:
    said = [
        f"({n}, '{placed}', {'NULL' if shipped is None else repr(shipped)})"
        for n, (placed, shipped) in enumerate(rows, 1)
    ]
    create = f"CREATE TABLE orders (id INTEGER, ordered_on {kind}, shipped_on {kind})"
    return Rows((create, f"INSERT INTO orders VALUES {', '.join(said)}"), ("orders",))


#: Three shipped the day they were placed, one five days later, one not yet.
SHIPPED_THAT_DAY = orders(
    "DATE",
    ("2026-06-01", "2026-06-01"), ("2026-06-02", "2026-06-07"), ("2026-06-03", None),
    ("2026-06-04", "2026-06-04"), ("2026-06-05", "2026-06-05"),
)  # fmt: skip


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_an_order_shipped_the_day_it_was_placed_was_placed(dialect) -> None:
    told = Told.of(SHIPPED_THAT_DAY, ORDERS, dialect)
    assert await told("inflow") == {"placed": 5, "shipped": 4}
    assert await told("transitions") == {"placed > shipped": 4}
    assert await told("stock") == {"placed": 1, "shipped": 4}
    # The three of the same day, before the one that took five.
    first_days = {"from": "2026-06-01", "to": "2026-06-06"}
    assert await told("transitions", **first_days) == {"placed > shipped": 3}
    assert await told("days", **first_days) == {"placed > shipped": 0}
    assert await told.order_holds() == {"placed": (5, 0), "shipped": (4, 0)}


async def test_documents_dated_one_day_do_not_stop_a_flow() -> None:
    told = Told.of(SHIPPED_THAT_DAY, ORDERS)
    report = await FlowChecker(SqlglotFlowCheckCompiler()).check(
        ORDERS, told.database, at=datetime(2026, 7, 1), offset_minutes=0
    )
    assert [report.of("order_holds", s).outcome for s in ("placed", "shipped")] == ["pass"] * 2
    # One shipped the day before it was placed is what the check is for.
    back = Told.of(orders("DATE", ("2026-06-02", "2026-06-01")), ORDERS)
    assert await back.order_holds() == {"placed": (1, 1), "shipped": (1, 0)}


#: LEAD-07: lead 05-11 09:00, open 05-18 10:00, quoted 06-02, and now its order, its
#: invoice and its payment all on 06-08.
ONE_DAY = (
    "UPDATE `tabPayment Entry` SET docstatus = 1, posting_date = '2026-06-08' WHERE name = 'PAY-03'",
    "UPDATE `tabSales Invoice` SET posting_date = '2026-06-08' WHERE name = 'INV-03'",
)


async def in_june(served: Served) -> dict[str, dict[str, float | None]]:
    june = datetime(2026, 6, 1), datetime(2026, 7, 1)
    figures = (await served.flows.read("lead-to-payment", "musteri", *june)).figures

    def said(given: Mapping[Any, Any]) -> dict[str, float | None]:
        return {
            k if isinstance(k, str) else " > ".join(k): None if v.value is None else float(v.value)
            for k, v in given.items()
        }

    return {
        "inflow": said(figures.inflow),
        "stock": said(figures.stock),
        "moves": said(figures.transitions),
        "days": said(figures.days),
        "late": said({s: one.share for s, one in figures.late.items()}),
    }


#: June as ``expected.yaml`` has it, with LEAD-07 also paid (it stood invoiced): worked out
#: from the rows before the change was written. The medians: quoted > ordered is LEAD-05's 7
#: days and LEAD-07's 6; ordered > invoiced is LEAD-07's 0 alone; invoiced > paid is LEAD-03's
#: 14 and LEAD-07's 0. Both payments of June came before they were due.
JUNE = {
    "inflow": {
        "new": 2, "open": 2, "quoted": 3, "ordered": 2, "invoiced": 1, "paid": 2, "lost": 1,
        "cancelled": 1,
    },
    "stock": {
        "new": 2, "open": 1, "quoted": 1, "ordered": 1, "invoiced": 0, "paid": 4, "lost": 2,
        "cancelled": 1,
    },
    "moves": {
        "new > open": 1, "open > quoted": 3, "open > lost": 1, "lost > open": 1,
        "quoted > ordered": 2, "ordered > cancelled": 1, "ordered > invoiced": 1,
        "invoiced > paid": 2,
    },
    "late": {"paid": 0},
}  # fmt: skip
JUNE_DAYS = {"quoted > ordered": 6.5, "ordered > invoiced": 0, "invoiced > paid": 7}


async def test_ordered_invoiced_and_paid_on_one_day_is_three_stages(tmp_path) -> None:
    served = Served(tmp_path, "musteri", least=1)
    for statement in ONE_DAY:
        served.change(statement)
    await served.flows.certify(served.world.flow, "musteri", by="ayse")
    june = await in_june(served)
    days = june.pop("days")
    assert june == JUNE
    assert {move: days[move] for move in JUNE_DAYS} == JUNE_DAYS


async def test_a_flow_certified_before_the_rules_changed_is_read_by_the_new_ones(tmp_path) -> None:
    # The file was kept by the version before (c. b59c695): same digest, same fingerprint,
    # still certified, and it is not written again.
    (kept,) = (FIXTURES / "kept").glob("*.yaml")
    served = Served(tmp_path, "musteri", least=1)
    served.folder.mkdir()
    shutil.copy(kept, served.folder)
    for statement in ONE_DAY:
        served.change(statement)
    looked = await served.flows.look("lead-to-payment", "musteri")
    assert looked.match == "exact"
    june = await in_june(served)
    del june["days"]
    assert june == JUNE
    assert [f.read_text() for f in served.folder.iterdir()] == [kept.read_text()]


TICKETS = Flow.model_validate(
    {
        "format": "truejoin-flow/0",
        "name": "tickets",
        "dialect": "postgres",
        "follows": "ticket",
        "objects": {"ticket": {"table": "ticket", "key": "id"}},
        "logs": {"changes": _logged("ticket", "id")},
        "stages": [
            {"id": "opened", "object": "ticket", "kind": "milestones", "at": "opened_at"},
            {"id": "waiting", "object": "ticket", "kind": "history", "log": "changes", "becomes": "waiting"},
            {"id": "closed", "object": "ticket", "kind": "history", "log": "changes", "becomes": "closed"},
        ],
    }
)  # fmt: skip


def tickets(*log: str) -> Rows:
    return Rows(
        (
            "CREATE TABLE ticket (id INTEGER, opened_at TIMESTAMP)",
            "CREATE TABLE ticket_log (ticket_id INTEGER, changed_at TIMESTAMP, "
            "was VARCHAR(16), became VARCHAR(16))",
            "INSERT INTO ticket VALUES (1, '2026-06-01 09:00:00'), (2, '2026-06-01 10:00:00')",
            f"INSERT INTO ticket_log VALUES {', '.join(log)}",
        ),
        ("ticket", "ticket_log"),
    )


#: Ticket 1's log has a row for every save, and two of them changed nothing.
EVERY_SAVE = tickets(
    "(1, '2026-06-02', 'open', 'waiting')", "(1, '2026-06-03', 'waiting', 'waiting')",
    "(1, '2026-06-04', 'waiting', 'waiting')", "(1, '2026-06-05', 'waiting', 'closed')",
    "(2, '2026-06-02', 'open', 'waiting')",
)  # fmt: skip


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_a_ticket_saved_while_it_waits_waits_once(dialect) -> None:
    told = Told.of(EVERY_SAVE, TICKETS, dialect)
    assert await told("inflow") == {"opened": 2, "waiting": 2, "closed": 1}
    assert await told("transitions") == {"opened > waiting": 2, "waiting > closed": 1}
    assert (await told("days"))["waiting > closed"] == 3


# -- rule 3: what is dropped -----------------------------------------------------------


async def test_a_time_after_a_further_one_that_day_is_dropped() -> None:
    told = Told.of(orders("TIMESTAMP", ("2026-06-01 16:00", "2026-06-01 09:00")), ORDERS)
    assert await told("inflow") == {"shipped": 1}
    assert await told.order_holds() == {"placed": (1, 1), "shipped": (1, 0)}


@pytest.mark.parametrize(
    ("placed", "shipped"),
    [
        ("2026-06-01 16:00", "2026-06-01"),  # that day, no telling when
        ("2026-06-01", "2026-06-01 09:00"),
        ("2026-06-01 16:00", "2026-06-01 16:00"),
    ],
)
async def test_nothing_says_which_came_first_and_nothing_is_dropped(placed, shipped) -> None:
    told = Told.of(orders("TIMESTAMP", (placed, shipped)), ORDERS)
    assert await told("transitions") == {"placed > shipped": 1}
    assert await told.order_holds() == {"placed": (1, 0), "shipped": (1, 0)}


@pytest.mark.parametrize("shipped", ["2026-05-31", "2026-05-31 09:00"])
async def test_a_day_before_is_before_whether_it_has_a_time_or_not(shipped) -> None:
    for placed in ("2026-06-01", "2026-06-01 08:00"):
        told = Told.of(orders("TIMESTAMP", (placed, shipped)), ORDERS)
        assert await told("inflow") == {"shipped": 1}


# -- rule 4: where a day stands --------------------------------------------------------


async def way(entries: Entries, dialect: str = "postgres", due: str | None = None) -> Told:
    return Told.of(records({"it": entries}, due), RECORDS, dialect)


async def test_a_day_stands_right_after_the_earlier_stage_and_before_a_further_one_at_that_moment():
    # Opened and lost in the same second, quoted that day. The rule puts the quotation right
    # after the opening; ordering days after times at one moment would put it after the loss.
    told = await way(
        {"new": "2026-06-01 09:00", "open": "2026-06-03 10:00", "quoted": "2026-06-03",
         "lost": "2026-06-03 10:00"}
    )  # fmt: skip
    await follows_the_paths(told, [["new", "open", "quoted", "lost"]])


async def test_a_day_with_no_earlier_time_in_it_stands_at_its_start() -> None:
    told = await way(
        {"new": "2026-06-01 09:00", "quoted": "2026-06-03", "lost": "2026-06-03 15:00"}
    )
    days = await told("days")
    # 39 hours to the start of that day, and 15 from it.
    assert days == {"new > quoted": 1.625, "quoted > lost": 0.625}


async def test_several_days_with_several_times_among_them() -> None:
    told = await way(
        {"new": "2026-06-03 08:00", "open": ["2026-06-03 09:00", "2026-06-03 14:00"],
         "lost": "2026-06-03 11:00", "quoted": "2026-06-03", "ordered": "2026-06-03",
         "paid": "2026-06-03"}
    )  # fmt: skip
    path = ["new", "open", "lost", "open", "quoted", "ordered", "paid"]
    await follows_the_paths(told, [path])


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_a_time_and_a_day_on_one_day_are_no_days_apart(dialect) -> None:
    # The day says "some time after ten": it stands at ten, and never before what it follows.
    told = await way({"new": "2026-06-03 10:00", "quoted": "2026-06-03"}, dialect)
    assert await told("days") == {"new > quoted": 0}


async def test_at_noon_of_such_a_day_the_object_stands_in_one_stage() -> None:
    told = await way(
        {"new": "2026-06-03 10:00", "quoted": "2026-06-03", "lost": "2026-06-03 15:00"}
    )
    for at, stands in (("09:00", {}), ("12:00", {"quoted": 1}), ("16:00", {"lost": 1})):
        moment = {"at": f"2026-06-03 {at}"}
        assert await told("stock", **moment) == stands
        assert await told("counted", **moment) == {"": sum(stands.values())}


async def test_a_day_is_late_by_its_own_date_and_not_by_where_it_stands() -> None:
    # Due on the third and quoted on the third: in time, though it stands after ten o'clock.
    entries = {"new": "2026-06-01 09:00", "open": "2026-06-03 10:00", "quoted": "2026-06-03"}
    told = await way(entries, due="2026-06-03")
    assert await told("late", "quoted") == {"late_share": 0, "judged": 1, "undated": 0}
    told = await way(entries, due="2026-06-02")
    assert (await told("late", "quoted"))["late_share"] == 1


async def test_a_day_is_not_moved_to_another_by_the_time_it_stands_at() -> None:
    entries = {"new": "2026-06-01 09:00", "open": "2026-06-03 23:00", "quoted": "2026-06-03"}
    told = await way(entries)
    query = SqlglotFlowCheckCompiler().compile(RECORDS).queries["clock_shift", None]
    (row,) = await told.database.execute_query(query.sql, query.bind({"minutes": 120}))
    assert row == {"shifted": 1, "entries": 3}  # the opening alone


# -- the price of reading a day from the value -----------------------------------------


async def test_a_log_row_at_exactly_midnight_is_read_as_a_day() -> None:
    # Lost at 00:00:00 and opened again at ten, by the clock. Read as a day, the loss stands
    # after the last earlier stage of that day: it ends lost, where it is open.
    told = await way(
        {"new": "2026-06-01 09:00", "open": ["2026-06-02 10:00", "2026-06-03 10:00"],
         "lost": "2026-06-03 00:00"}
    )  # fmt: skip
    await follows_the_paths(told, [["new", "open", "lost"]])
    # A second later it is a time like any other.
    told = await way(
        {"new": "2026-06-01 09:00", "open": ["2026-06-02 10:00", "2026-06-03 10:00"],
         "lost": "2026-06-03 00:00:01"}
    )  # fmt: skip
    await follows_the_paths(told, [["new", "open", "lost", "open"]])


async def test_a_time_that_happens_to_be_midnight_is_read_as_a_day() -> None:
    # Shipped nine hours before it was placed, by the clock: as a day it says "that day".
    told = Told.of(orders("TIMESTAMP", ("2026-06-01 09:00", "2026-06-01 00:00")), ORDERS)
    assert await told("transitions") == {"placed > shipped": 1}
    assert await told("days") == {"placed > shipped": 0}


# -- rule 5, and what it does not reach ------------------------------------------------


async def test_a_stage_entered_again_after_another_is_an_entry() -> None:
    told = await way({"new": "2026-06-01 09:00", "open": ["2026-06-02 10:00", "2026-06-04 10:00"],
                      "lost": "2026-06-03 10:00"})  # fmt: skip
    await follows_the_paths(told, [["new", "open", "lost", "open"]])


async def test_a_row_that_changes_nothing_after_a_date_takes_the_object_back() -> None:
    # A limit, said in docs/docs/flows.md: the row says "open" and the object stands in
    # "quoted". A condition on the log leaves out the rows that changed nothing.
    entries = {"new": "2026-06-01 09:00", "open": ["2026-06-02 10:00", "2026-06-05 10:00"],
               "quoted": "2026-06-03"}  # fmt: skip
    await follows_the_paths(await way(entries), [["new", "open", "quoted", "open"]])
    only_changes = changed(
        RECORDS, logs__changes__counts=[{"expr": "was IS NULL OR was <> became"}]
    )
    told = Told.of(records({"it": entries}), only_changes)
    await follows_the_paths(told, [["new", "open", "quoted"]])


# -- the rules again, in Python --------------------------------------------------------


def by_the_rules(entries: Entries) -> tuple[list[tuple[str, datetime]], set[str]]:
    """A record's path with the moment each stay begins, and the stages dropped.

    Rules 3 to 5 as they are written in the plan, one after the other and in no hurry.
    """
    said = [(s, datetime.fromisoformat(m)) for s in entries for m in _several(entries[s])]
    dated = [(s, m) for s, m in said if READ_FROM[s] != "the log"]

    def only_a_day(moment: datetime) -> bool:
        return moment.time() == time()

    def before(one: datetime, other: datetime) -> bool:
        if only_a_day(one) or only_a_day(other):
            return one.date() < other.date()
        return one < other

    dropped = {s for s, m in dated if any(STEP[g] > STEP[s] and before(n, m) for g, n in dated)}
    left = [(s, m) for s, m in said if s not in dropped]
    times = sorted(
        {one for one in left if not only_a_day(one[1])}, key=lambda e: (e[1], STEP[e[0]])
    )
    days = sorted({one for one in left if only_a_day(one[1])}, key=lambda e: (e[1], STEP[e[0]]))
    # Each day goes into the line of times: at its start, or right after a time of an earlier stage.
    after: dict[int | datetime, list[tuple[str, datetime]]] = {}
    for stage, day in days:
        earlier = [
            place
            for place, (other, moment) in enumerate(times)
            if moment.date() == day.date() and STEP[other] < STEP[stage]
        ]
        spot = earlier[-1] if earlier else day
        after.setdefault(spot, []).append((stage, times[earlier[-1]][1] if earlier else day))
    line = [(moment, 1, [(stage, moment), *after.get(place, [])])
            for place, (stage, moment) in enumerate(times)]  # fmt: skip
    line += [(spot, 0, at_start) for spot, at_start in after.items() if isinstance(spot, datetime)]
    path: list[tuple[str, datetime]] = []
    for _, _, stays in sorted(line, key=lambda one: one[:2]):
        for stage, moment in stays:
            if not path or path[-1][0] != stage:
                path.append((stage, moment))
    return path, dropped


def anyhow(seed: int, how_many: int = 120) -> dict[str, dict[str, Any]]:
    """Records whose entries fall on three days, at few enough hours that many meet."""
    chance = random.Random(seed)
    hours = ("00:00", "09:00", "09:00", "14:00", "23:00")
    start = datetime(2026, 6, 1)
    made: dict[str, dict[str, Any]] = {}
    for number in range(how_many):

        def moment(hour: str) -> str:
            return f"{(start + timedelta(days=chance.randrange(3))).date()} {hour}"

        entries: dict[str, Any] = {"new": moment(chance.choice(hours))}
        for stage, source in list(READ_FROM.items())[1:]:
            if chance.random() < 0.6:
                times = [moment(chance.choice(hours)) for _ in range(chance.randint(1, 3))]
                entries[stage] = times if source == "the log" else moment("00:00")
        made[f"r{number}"] = entries
    return made


def test_the_rules_in_python_give_what_was_worked_out_by_hand() -> None:
    for name, entries in CASES.items():
        assert [stage for stage, _ in by_the_rules(entries)[0]] == PATHS[name], name


async def holds_to_the_rules(told: Told, made: Mapping[str, Entries]) -> None:
    """Every figure of ``made`` is the one the rules give when read in Python."""
    ways = {name: by_the_rules(entries) for name, entries in made.items()}
    await follows_the_paths(told, [[stage for stage, _ in path] for path, _ in ways.values()])
    entered = Counter(s for e in made.values() for s in e if READ_FROM[s] != "the log")
    dropped = Counter(stage for _, stages in ways.values() for stage in stages)
    assert await told.order_holds() == {s: (n, dropped[s]) for s, n in entered.items()}
    # At any moment each record stands in one stage from its first entry on, and what entered
    # less what left is what stands there.
    for at in ("2026-06-01 09:00:01", "2026-06-02 12:00", "2026-06-02 14:00", "2026-06-03 23:30"):
        moment = datetime.fromisoformat(at)
        stands = Counter(
            [stage for stage, entered in path if entered < moment][-1]
            for path, _ in ways.values()
            if path[0][1] < moment
        )
        stock = await told("stock", at=at)
        assert stock == stands
        assert await told("counted", at=at) == {"": stands.total()}
        since = {"from": EVER["from"], "to": at}
        came, went = await told("inflow", **since), await told("outflow", **since)
        assert {s: came[s] - went.get(s, 0) for s in came if came[s] != went.get(s, 0)} == stock


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("seed", range(3))
async def test_entries_nobody_chose_are_counted_as_the_rules_say(seed, dialect) -> None:
    made = anyhow(seed)
    await holds_to_the_rules(Told.of(records(made), RECORDS, dialect), made)


# -- the text --------------------------------------------------------------------------


def test_the_day_of_a_moment_is_written_as_each_engine_has_it() -> None:
    said = {
        dialect: " ".join(
            SqlglotFlowCompiler()
            .compile(changed(RECORDS, dialect=dialect))
            .query("stock")
            .sql.split()
        )
        for dialect in DIALECTS
    }
    assert "CAST(CAST(moment AS DATE) AS TIMESTAMP) AS on_day" in said["postgres"]
    assert "CAST(CAST(moment AS DATE) AS DATETIME(6)) AS on_day" in said["mysql"]
    assert "CAST(CAST(moment AS DATE) AS DATETIME2) AS on_day" in said["tsql"]
    # A DATE of Oracle's keeps the time of day, and its TRUNC(d, 'DAY') is the week's first.
    assert "CAST(TRUNC(moment) AS TIMESTAMP) AS on_day" in said["oracle"]
    assert "AS DATE)" not in said["oracle"]
