"""The worlds' flows drawn, kept and known again, held to ``spike/store/hand.yaml``.

It was worked out by hand before the trial ran (what the first run corrected is marked in
it). The moves are the ones the compiled SQL finds in the worlds on DuckDB, and what a
flow reads of a database is what the compiler says it touches.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path
from typing import Any

import pytest
import sqlglot
import yaml
from sqlglot import exp

from bench.discovery.worlds import ENGINE_OF, WorldGateway
from tests.flows.support import EVER, BindingDuckDb, FlowWorld, ask, load_world
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.application.flows.reuse import fingerprint_here, reusable_here
from truejoin.application.flows.statements import Statements
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.dashboards.table_profile import ColumnProfile, TableProfile, kind_of
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.layout import laid_out, moves_back, overlap, placed
from truejoin.ports.table_profiler import TableProfileError

BY_HAND: dict[str, Any] = yaml.safe_load(
    (
        Path(__file__).parents[2] / "docs" / "plans" / "flows" / "spike" / "store" / "hand.yaml"
    ).read_text(encoding="utf-8")
)
WORLD_OF = {"supply-chain": "tedarik", "lead-to-payment": "musteri"}
WHEN = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
compiler = SqlglotFlowCompiler()
statements = Statements(compiler)

Places = dict[str, tuple[float, float]]
Moves = list[tuple[str, str]]


# -- where the stages go ---------------------------------------------------------------


async def seen(name: str) -> tuple[list[str], Moves]:
    """The stages of a world's flow, and every move its data has ever made."""
    world = load_world(WORLD_OF[name])
    flow = world.flows[name]
    moves = await ask(
        BindingDuckDb.holding(world), compiler.compile(flow).query("transitions"), **EVER
    )
    pairs = [tuple(move.split(" > ")) for move in moves]
    return [stage.id for stage in flow.stages], [(a, b) for a, b in pairs]


def as_written(positions: dict[str, list[float]]) -> Places:
    return {stage: (x, y) for stage, (x, y) in positions.items()}


def overlapping(positions: Places) -> int:
    return sum(overlap(a, b) for a, b in combinations(positions.values(), 2))


@pytest.mark.parametrize("name", WORLD_OF)
async def test_a_worlds_stages_go_where_they_were_put_by_hand(name: str) -> None:
    stages, moves = await seen(name)
    positions = laid_out(stages, moves)
    back = moves_back(stages, moves)
    assert positions == as_written(BY_HAND[name]["positions"])
    assert [list(move) for move in back] == BY_HAND[name]["back"]
    assert overlapping(positions) == 0
    assert all(positions[a][0] < positions[b][0] for a, b in moves if (a, b) not in back)


@pytest.mark.parametrize(
    ("case", "name", "later"),
    [
        ("a_stage_at_the_end", "supply-chain", ["returned"]),
        ("two_side_stages", "lead-to-payment", ["cancelled", "lost"]),
    ],
)
async def test_a_stage_added_later_goes_where_a_fresh_layout_puts_it(case, name, later) -> None:
    stages, moves = await seen(name)
    by_hand = BY_HAND["stays"][case]

    def among(present: set[str]) -> tuple[list[str], Moves]:
        return [s for s in stages if s in present], [m for m in moves if set(m) <= present]

    present = set(stages) - set(later)
    before = positions = laid_out(*among(present))
    for stage in later:
        present = present | {stage}
        positions = placed(positions, *among(present))
    assert sum(positions[stage] != place for stage, place in before.items()) == by_hand["moved"]
    assert {stage: positions[stage] for stage in later} == as_written(by_hand["placed"])
    assert positions == laid_out(stages, moves) and overlapping(positions) == 0


async def test_a_stage_added_in_between_moves_nothing_and_lies_over_nothing() -> None:
    stages, moves = await seen("supply-chain")
    by_hand = BY_HAND["stays"]["a_stage_in_between"]
    before = laid_out(stages, moves)
    at = stages.index("received") + 1
    more = [*stages[:at], "inspected", *stages[at:]]
    seen_since = [*moves, ("received", "inspected"), ("inspected", "stored")]
    after, afresh = placed(before, more, seen_since), laid_out(more, seen_since)

    assert sum(after[stage] != place for stage, place in before.items()) == by_hand["moved"]
    assert {"inspected": after["inspected"]} == as_written(by_hand["placed"])
    would_move = sum(afresh[stage] != place for stage, place in before.items())
    assert would_move == by_hand["a_fresh_layout_would_move"]
    assert overlapping(after) == 0
    assert all(after[a][0] < after[b][0] for a, b in seen_since)


# -- a database known again ------------------------------------------------------------


class Catalog:
    """What a database's catalog says of its tables. It has nothing to say of their rows."""

    def __init__(self, kinds: dict[str, dict[str, str]]) -> None:
        self.kinds = kinds

    async def tables(self) -> dict[str, int | None]:
        return dict.fromkeys(self.kinds)

    async def outline(self, table: str) -> TableProfile:
        if not self.kinds[table]:
            raise TableProfileError(f"no table '{table}' to profile")
        columns = [ColumnProfile(name, kind, kind) for name, kind in self.kinds[table].items()]
        return TableProfile(table, None, 0, False, tuple(columns))


def kinds_of(world: FlowWorld) -> dict[str, dict[str, str]]:
    """Each table's columns and their kinds, from the types the world's schema writes."""
    kinds = {}
    for statement in world.statements:
        tree = sqlglot.parse_one(statement, dialect=world.dialect)
        if isinstance(tree, exp.Create):
            kinds[tree.find(exp.Table).name] = {
                column.name: kind_of(column.args["kind"].sql(dialect=world.dialect))
                for column in tree.find_all(exp.ColumnDef)
            }
    return kinds


def _upper_columns(kinds: dict[str, dict[str, str]]) -> None:
    for table, columns in kinds.items():
        kinds[table] = {name.upper(): kind for name, kind in columns.items()}


CHANGES: dict[str, Any] = {
    "unchanged": lambda kinds: None,
    "a_column_it_does_not_read_added": lambda k: k["purchase_order"].update(note="text"),
    "a_table_it_does_not_read_added": lambda k: k.update(audit_log={"id": "integer"}),
    "a_column_it_does_not_read_changes_kind": lambda k: k["purchase_order"].update(
        partner_id="text"
    ),
    "a_column_it_reads_changes_kind": lambda k: k["purchase_order"].update(amount_total="text"),
    "a_column_it_reads_is_gone": lambda k: k["purchase_order"].pop("date_planned"),
    "its_share_column_changes_kind": lambda k: k["stock_move"].update(product_uom_qty="text"),
    "names_in_upper_case": _upper_columns,
}


def supply() -> tuple[Flow, dict[str, dict[str, str]]]:
    world = load_world("tedarik")
    return world.flows["supply-chain"], kinds_of(world)


async def compared(change: Any) -> str:
    """How the supply world's database, changed, compares with the one the flow was read on."""
    flow, kinds = supply()
    now = copy.deepcopy(kinds)
    change(now)
    certified_on = await fingerprint_here(statements, Catalog(kinds), flow)
    assert certified_on is not None
    return certified_on.against(await fingerprint_here(statements, Catalog(now), flow))


def test_every_case_worked_out_by_hand_is_asked() -> None:
    assert set(CHANGES) == set(BY_HAND["known_again"])


@pytest.mark.parametrize("case", CHANGES)
async def test_a_database_is_known_again_by_what_the_flow_reads(case: str) -> None:
    assert await compared(CHANGES[case]) == BY_HAND["known_again"][case]


async def test_a_table_name_in_another_case_is_not_known_again() -> None:
    # A limit, recorded in ANALIZ 5.6 and shared with the dashboards: columns are compared
    # whatever their case, tables are not. If this comes to say "exact", say so there.
    def upper(kinds: dict[str, dict[str, str]]) -> None:
        for table in list(kinds):
            kinds[table.upper()] = kinds.pop(table)

    assert await compared(upper) == "none"


async def test_a_database_without_a_table_or_a_catalog_for_it_is_another_one() -> None:
    assert await compared(lambda kinds: kinds.pop("stock_move")) == "none"
    assert await compared(lambda kinds: kinds.update(stock_move={})) == "none"


async def test_a_flow_that_cannot_be_written_fits_no_database() -> None:
    flow, kinds = supply()
    measure = flow.measures["amount"].model_copy(update={"expr": "(SELECT 1)"})
    odd = flow.model_copy(update={"measures": {"amount": measure}})
    assert await fingerprint_here(statements, Catalog(kinds), odd) is None


@pytest.mark.parametrize("name", WORLD_OF)
async def test_the_fingerprint_of_a_connected_database_reads_no_row(name: str) -> None:
    world = load_world(WORLD_OF[name])

    async def here() -> Fingerprint | None:
        gateway = WorldGateway(world)  # type: ignore[arg-type]  # it reads the tables' names only
        profiler = SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote)
        found = await fingerprint_here(statements, profiler, world.flows[name])
        assert gateway.speaking.asked == []
        return found

    first = await here()
    assert first is not None and first.against(await here()) == "exact"


async def test_the_kept_flows_that_fit_the_same_ones_first(tmp_path: Path) -> None:
    flow, kinds = supply()
    store = FileFlowStore(tmp_path)

    async def keep(flow: Flow, on: dict[str, dict[str, str]], days: int) -> str:
        mark = await fingerprint_here(statements, Catalog(on), flow)
        assert mark is not None
        when = WHEN + timedelta(days=days)
        return store.save(flow.certify(by="ayse", at=when), mark, when).name

    added = copy.deepcopy(kinds)
    added["purchase_order"]["note"] = "text"
    shorter = flow.model_copy(update={"late": []})
    unmeasured = flow.model_copy(update={"late": [], "measures": {}})
    same, newer, other = [
        await keep(flow, kinds, 0), await keep(shorter, kinds, 1), await keep(unmeasured, added, 2),
    ]  # fmt: skip
    customers = load_world("musteri")
    await keep(customers.flows["lead-to-payment"], kinds_of(customers), 3)

    async def fitting(dialect: str, database: dict[str, dict[str, str]]) -> list[tuple[str, str]]:
        found = await reusable_here(store.all(), statements, Catalog(database), dialect)
        return [(one.stored.name, one.match) for one in found]

    # The newest differs in a column it does not read, so it comes last.
    assert await fitting("postgres", kinds) == [
        (newer, "exact"), (same, "exact"), (other, "compatible"),
    ]  # fmt: skip
    # The same tables on another engine are read with other SQL: not these definitions.
    assert await fitting("oracle", kinds) == []
    kinds["purchase_order"].pop("date_approve")
    assert await fitting("postgres", kinds) == []
