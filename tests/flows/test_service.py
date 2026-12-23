"""Certifying a flow, keeping it and reading its figures, on the worlds' data on DuckDB.

The service is the one the product builds (``bootstrap.build_container``); only the
database behind it stands in.
"""

from __future__ import annotations

import asyncio
import math
import threading
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from pathlib import Path

import pytest
import yaml

from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import EVER, Connection, Served, check_served, load_world, moments_of
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore, name_of
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.application.flows import service as made
from truejoin.application.flows.service import (
    LOOKS_AT_ONCE,
    READS_AT_ONCE,
    DatabaseUnsaidError,
    FlowAlteredError,
    FlowBlockedError,
    FlowBusyError,
    FlowMisfitError,
    FlowRefusedError,
    FlowSourceError,
    FlowUnknownError,
    FlowWindowError,
)
from truejoin.application.flows.statements import Statements
from truejoin.application.settings import DatabaseConfig
from truejoin.domain.flows.figures import Given, given
from truejoin.domain.flows.flow import Flow, Layout
from truejoin.domain.gateway.errors import DatabaseNotConfiguredError
from truejoin.ports.flow_sql import FlowSqlError
from truejoin.ports.flow_store import FlowStoreError

SUPPLY = load_world("tedarik")
CUSTOMER = load_world("musteri")
JUNE = moments_of(SUPPLY.expected["windows"]["june"])
MAY = moments_of(SUPPLY.expected["windows"]["may"])


@pytest.fixture
def supply(tmp_path: Path) -> Served:
    return Served(tmp_path, "tedarik")


async def certified(served: Served, flow: Flow | None = None, **given):
    flow = flow or served.world.flow
    return await served.flows.certify(flow, served.world.name, **({"by": "ayse"} | given))


async def june(served: Served, flow: Flow | None = None):
    name = (flow or served.world.flow).name
    window = moments_of(served.world.expected["windows"]["june"])
    reading = await served.flows.read(name, served.world.name, window["from"], window["to"])
    return reading.figures


def many_units(served: Served) -> Flow:
    """The supply flow with its amounts in two currencies: the unit check says stop."""
    served.change("UPDATE purchase_order SET currency = 'XXX' WHERE id = 1")
    return served.world.flow


# -- every figure worked out by hand ---------------------------------------------------


@pytest.mark.parametrize(("name", "held"), [("tedarik", 24), ("musteri", 27)])
async def test_every_figure_worked_out_by_hand_comes_out_of_the_service(
    tmp_path: Path, name: str, held: int
) -> None:
    served = Served(tmp_path, name, least=1)
    assert len(await check_served(served.world, served.flows, name)) == held
    assert served.factory.open == 0


# -- certifying ------------------------------------------------------------------------


async def test_a_certified_flow_is_kept_with_a_place_for_every_stage(supply: Served) -> None:
    made_of = await certified(supply)
    (kept,) = supply.flows.kept()
    assert kept == made_of.stored and kept.flow.status == "certified"
    assert kept.flow.certification.by == "ayse" and kept.flow.certification.accepted == ()
    assert set(kept.flow.layout.positions) == {stage.id for stage in SUPPLY.flow.stages}
    # Each to the right of the one it was come to from: the moves of the data were asked for.
    assert kept.flow.layout.positions["delivered"][0] == 1200
    assert made_of.checked.offset_minutes == 0 and made_of.replaced == ()


async def test_a_flow_of_todays_states_is_placed_in_its_order(supply: Served) -> None:
    orders = SUPPLY.flows["work-orders"]
    kept = (await certified(supply, orders)).stored.flow
    assert [kept.layout.positions[s.id][0] for s in orders.stages] == [0, 240, 480]


async def test_a_stop_keeps_it_from_being_certified_until_it_is_accepted_by_name(
    supply: Served,
) -> None:
    flow = many_units(supply)
    with pytest.raises(FlowBlockedError) as refused:
        await certified(supply, flow, accepted=frozenset({"has_objects"}))
    assert [r.name for r in refused.value.blocking] == ["units"]
    assert refused.value.checked.report.results and supply.flows.kept() == []

    kept = (await certified(supply, flow, accepted=frozenset({"units"}))).stored.flow
    assert kept.certification.accepted == ("units",)


async def test_a_check_the_source_did_not_answer_is_accepted_by_nobody(supply: Served) -> None:
    async def broken(statement: str) -> None:
        if "COUNT(DISTINCT" in statement:
            raise RuntimeError("the row 4711 is broken")

    supply.factory.before = broken
    checked = await supply.flows.check(SUPPLY.flow, "tedarik")
    failed = frozenset(r.name for r in checked.report.results if "failed" in r.detail)
    assert failed
    with pytest.raises(FlowBlockedError) as refused:
        await certified(supply, accepted=failed)
    assert {r.name for r in refused.value.blocking} == failed
    assert "4711" not in str(refused.value) and supply.flows.kept() == []


async def test_certifying_removes_every_other_kept_flow_of_the_name(supply: Served) -> None:
    first = (await certified(supply)).stored
    other = (await certified(supply, SUPPLY.flows["work-orders"])).stored
    again = await certified(supply, changed(SUPPLY.flow, measures={}))
    assert [old.name for old in again.replaced] == [first.name]
    # From the folder, and not only from what is shown of it.
    assert {kept.name for kept in supply.flows.store.all()} == {again.stored.name, other.name}


async def test_a_definition_kept_under_another_name_is_replaced_and_said(supply: Served) -> None:
    # The store keeps one file for a definition: a flow renamed takes the old one's place.
    await certified(supply)
    renamed = SUPPLY.flow.model_copy(update={"name": "purchases"})
    again = await certified(supply, renamed)
    assert [old.flow.name for old in again.replaced] == ["supply-chain"]
    assert [kept.flow.name for kept in supply.flows.kept()] == ["purchases"]


async def test_a_copy_somebody_left_in_the_folder_does_not_stop_a_certification(
    supply: Served,
) -> None:
    first = (await certified(supply)).stored
    copy = supply.folder / "supply-chain (copy).yaml"
    copy.write_text((supply.folder / f"{first.name}.yaml").read_text())
    again = await certified(supply, changed(SUPPLY.flow, measures={}))
    assert again.unfinished == () and [old.name for old in again.replaced] == [first.name]
    assert supply.flows.kept() == [again.stored] and copy.exists()


@pytest.mark.parametrize("error", [FlowStoreError("busy"), RuntimeError("the row 4711")])
async def test_what_fails_after_a_flow_is_kept_is_said_beside_it(
    supply: Served, monkeypatch, error: Exception
) -> None:
    first = (await certified(supply)).stored

    def refuse(self: FileFlowStore, name: str) -> bool:
        raise error

    monkeypatch.setattr(FileFlowStore, "remove", refuse)
    again = await certified(supply, changed(SUPPLY.flow, measures={}))
    assert supply.flows.kept() == [again.stored] and again.replaced == (first,)
    (left,) = again.unfinished
    assert (left.step, left.stored, left.kind) == ("remove", first, type(error).__name__)


async def test_the_positions_a_file_brings_are_kept(supply: Served) -> None:
    dragged = SUPPLY.flow.model_copy(update={"layout": Layout(positions={"stored": (7, 900)})})
    positions = (await certified(supply, dragged)).stored.flow.layout.positions
    assert positions["stored"] == (7, 900) and len(positions) == 7


async def test_stages_already_placed_stay_when_a_file_brings_no_positions(supply: Served) -> None:
    dragged = SUPPLY.flow.model_copy(update={"layout": Layout(positions={"stored": (7, 900)})})
    before = (await certified(supply, dragged)).stored.flow.layout.positions
    after = (await certified(supply, changed(SUPPLY.flow, measures={}))).stored.flow
    assert after.layout.positions == before


@pytest.mark.parametrize("place", [(float("nan"), 0), (0, float("inf"))])
async def test_a_position_that_is_no_place_is_refused(supply: Served, place) -> None:
    flow = SUPPLY.flow.model_copy(update={"layout": Layout(positions={"stored": place})})
    with pytest.raises(FlowRefusedError, match="stored"):
        await certified(supply, flow)


@pytest.mark.parametrize("name", ["a/b", "..", " ", "a\nb", "x" * 101])
async def test_a_name_that_is_no_address_is_refused(supply: Served, name: str) -> None:
    with pytest.raises(FlowRefusedError, match="name"):
        await certified(supply, SUPPLY.flow.model_copy(update={"name": name}))


async def test_a_flow_of_another_dialect_or_schema_is_refused(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik", "musteri")
    with pytest.raises(FlowMisfitError, match="written for mysql"):
        await served.flows.certify(CUSTOMER.flow, "tedarik", by="ayse")
    lacking = changed(SUPPLY.flow, measures__amount__expr="no_such_column")
    with pytest.raises(FlowSqlError, match="no_such_column"):
        await served.flows.check(lacking, "tedarik")


async def test_a_table_this_server_does_not_serve_is_in_no_flow(tmp_path: Path) -> None:
    await certified(Served(tmp_path, "tedarik"))
    hiding = Served(tmp_path, "tedarik", excluded_tables=["stock_move"])
    with pytest.raises(FlowRefusedError, match="does not serve"):
        await certified(hiding)
    with pytest.raises(FlowRefusedError, match="does not serve"):
        await june(hiding)
    assert await hiding.flows.fitting("tedarik") == []


# -- reading ---------------------------------------------------------------------------


async def test_a_name_nobody_certified_is_unknown(supply: Served) -> None:
    with pytest.raises(FlowUnknownError):
        await june(supply)


async def test_a_schema_that_changed_is_refused_and_one_that_grew_is_not(supply: Served) -> None:
    await certified(supply)
    assert (await supply.flows.look("supply-chain", "tedarik")).match == "exact"
    supply.change("ALTER TABLE purchase_order ADD COLUMN note TEXT")
    assert (await supply.flows.look("supply-chain", "tedarik")).match == "compatible"
    assert (await june(supply)).counted.value == 11
    supply.factory.since["purchase_order", "amount_total"] = "VARCHAR"
    for refused in (supply.flows.look("supply-chain", "tedarik"), june(supply)):
        with pytest.raises(FlowMisfitError, match="certif.* again"):
            await refused
    assert await supply.flows.fitting("tedarik") == []


def _without_a_table(supply: Served) -> None:
    supply.change("DROP TABLE stock_move")

    class Fewer(Connection):
        async def get_tables(self) -> list[str]:
            return [name for name in await super().get_tables() if name != "stock_move"]

    supply.factory.create = lambda config: Fewer(supply.world, supply.factory)


def _without_a_column(supply: Served) -> None:
    supply.factory.since["purchase_order", "amount_total"] = None


@pytest.mark.parametrize("lose", [_without_a_table, _without_a_column])
async def test_a_database_without_what_the_flow_reads_is_not_said_to_have_changed(
    supply: Served, lose
) -> None:
    await certified(supply)
    lose(supply)
    for refused in (supply.flows.look("supply-chain", "tedarik"), june(supply)):
        with pytest.raises(FlowMisfitError, match="not one the flow 'supply-chain' is for") as no:
            await refused
        said = str(no.value)
        assert "'tedarik'" in said and "changed" not in said and "again" not in said
        assert "stock_move" not in said and "amount_total" not in said
    assert await supply.flows.fitting("tedarik") == []


async def test_a_stage_with_no_place_in_its_file_is_told_one(supply: Served) -> None:
    kept = (await certified(supply)).stored
    file = supply.folder / f"{kept.name}.yaml"
    content = yaml.safe_load(file.read_text())
    content["flow"]["layout"]["positions"]["requested"] = [float("nan"), 0]
    file.write_text(yaml.safe_dump(content))
    before = kept.flow.layout.positions
    positions = (await supply.flows.look("supply-chain", "tedarik")).stored.flow.layout.positions
    assert list(positions) == list(before) and all(map(math.isfinite, positions["requested"]))
    assert {s: at for s, at in positions.items() if s != "requested"} == {
        s: at for s, at in before.items() if s != "requested"
    }
    # And a place for good at the next certification, among the others.
    again = (await certified(supply)).stored.flow.layout.positions
    assert again.keys() == before.keys() and all(map(math.isfinite, again["requested"]))


async def test_a_file_changed_by_hand_is_refused_and_said_to_be_one(supply: Served) -> None:
    kept = (await certified(supply)).stored
    file = supply.folder / f"{kept.name}.yaml"
    file.write_text(file.read_text().replace("state <> 'cancel'", "state = 'done'"))
    with pytest.raises(FlowAlteredError, match="by hand"):
        await june(supply)
    assert [s.flow.name for s in supply.flows.altered()] == ["supply-chain"]
    assert await supply.flows.fitting("tedarik") == [] == supply.flows.kept()
    # Certified again, the changed file is gone.
    await certified(supply)
    assert supply.flows.altered() == [] and (await june(supply)).counted.value == 11


async def test_of_two_of_a_name_the_newest_is_read(supply: Served) -> None:
    await certified(supply)
    older = changed(SUPPLY.flow, measures={}).certify(by="x", at=datetime(2020, 1, 1, tzinfo=UTC))
    mark = supply.flows.kept()[0].fingerprint
    FileFlowStore(supply.folder).save(older, mark, datetime(2020, 1, 1, tzinfo=UTC))
    assert (await june(supply)).amounts
    assert [r.stored.flow.digest for r in await supply.flows.fitting("tedarik")] == [
        SUPPLY.flow.digest
    ]
    assert name_of(older) not in {s.name for s in supply.flows.kept()}


async def test_a_window_has_a_start_before_its_end_on_the_databases_clock(supply: Served) -> None:
    await certified(supply)
    start, end = JUNE["from"], JUNE["to"]
    for a, b in (
        (end, start),
        (start, start),
        (start.replace(tzinfo=UTC), end.replace(tzinfo=UTC)),
    ):
        with pytest.raises(FlowWindowError):
            await supply.flows.read("supply-chain", "tedarik", a, b)


async def test_moves_and_their_days_come_in_the_definitions_order(supply: Served) -> None:
    await certified(supply)
    read = []
    for backwards in (False, True):
        supply.factory.hands_back = partial(sorted, key=str, reverse=backwards)
        figures = await june(supply)
        read.append((list(figures.transitions), list(figures.days)))
    place = [stage.id for stage in SUPPLY.flow.stages].index
    ordered = sorted(read[0][0], key=lambda move: (place(move[0]), place(move[1])))
    assert len(ordered) > 2
    assert read == [(ordered, ordered)] * 2


async def test_a_source_that_does_not_answer_is_named_by_kind_only(supply: Served) -> None:
    await certified(supply)

    async def broken(statement: str) -> None:
        raise RuntimeError("SELECT ... the row 4711 is broken")

    supply.factory.before = broken
    with pytest.raises(FlowSourceError, match="RuntimeError") as refused:
        await june(supply)
    assert "4711" not in str(refused.value) and "SELECT" not in str(refused.value)
    assert refused.value.__suppress_context__ and supply.factory.open == 0


async def test_a_question_that_takes_too_long_is_given_up(supply: Served) -> None:
    await certified(supply)

    async def slow(statement: str) -> None:
        await asyncio.sleep(5)

    supply.factory.before = slow
    impatient = replace(supply.flows, query_seconds=0.01)
    with pytest.raises(FlowSourceError, match="TimeoutError"):
        await impatient.read("supply-chain", "tedarik", JUNE["from"], JUNE["to"])


@pytest.mark.parametrize("step", ["connect", "get_tables", "get_table_schema", "disconnect"])
async def test_a_source_that_stalls_beside_a_statement_is_given_up_and_gives_its_place_back(
    supply: Served, step: str
) -> None:
    await certified(supply)
    supply.factory.stalled = {step}
    flows = replace(supply.flows, query_seconds=0.05, wait_seconds=0.05)

    async def given_up(asked) -> None:
        with pytest.raises(FlowSourceError, match="did not answer .TimeoutError."):
            await asyncio.wait_for(asked, 5)

    # More of each than have a place: none is left waiting, and none is told it is busy.
    for _ in range(max(READS_AT_ONCE, LOOKS_AT_ONCE) + 1):
        await given_up(flows.read("supply-chain", "tedarik", JUNE["from"], JUNE["to"]))
        await given_up(flows.look("supply-chain", "tedarik"))
        await given_up(flows.fitting("tedarik"))
    await given_up(flows.check(SUPPLY.flow, "tedarik"))
    await given_up(flows.certify(SUPPLY.flow, "tedarik", by="ayse"))
    supply.factory.stalled = set()
    assert (await june(supply)).counted.value == 11


@pytest.mark.parametrize(
    "step", ["connect", "get_tables", "get_table_schema", "statement", "disconnect"]
)
async def test_a_driver_that_will_not_be_given_up_holds_nothing_up(
    supply: Served, step: str
) -> None:
    # asyncpg, cancelled on a connection that went silent, waits on that connection.
    await certified(supply)

    async def statement(sql: str) -> None:
        await supply.factory.reached("statement")

    supply.factory.before = statement
    supply.factory.stalled, supply.factory.stubborn = {step}, True
    flows = replace(supply.flows, query_seconds=0.05, wait_seconds=0.05)
    for _ in range(READS_AT_ONCE + 1):
        with pytest.raises(FlowSourceError, match="TimeoutError"):
            await asyncio.wait_for(
                flows.read("supply-chain", "tedarik", JUNE["from"], JUNE["to"]), 5
            )
    supply.factory.stalled = set()
    assert (await june(supply)).counted.value == 11


async def test_a_connection_that_was_not_made_in_time_is_let_go(supply: Served) -> None:
    await certified(supply)

    class Halfway(Connection):
        async def connect(self) -> None:
            await super().connect()
            await asyncio.Event().wait()  # a pool is open, and its first question hangs

    supply.factory.create = lambda config: Halfway(supply.world, supply.factory)
    with pytest.raises(FlowSourceError, match="TimeoutError"):
        impatient = replace(supply.flows, query_seconds=0.05)
        await asyncio.wait_for(impatient.look("supply-chain", "tedarik"), 5)
    assert supply.factory.open == 0


# -- which account ---------------------------------------------------------------------


@pytest.mark.parametrize("readonly", ["", "reader"])
async def test_a_database_is_asked_with_its_read_only_account_when_it_has_one(
    supply: Served, readonly: str
) -> None:
    supply.container.settings.databases[0].readonly_username = readonly
    await supply.flows.check(SUPPLY.flow, "tedarik")
    await certified(supply)
    await june(supply)
    await supply.flows.look("supply-chain", "tedarik")
    await supply.flows.fitting("tedarik")
    assert supply.factory.accounts == [readonly or "u"] * 5


# -- which database --------------------------------------------------------------------


def test_one_database_need_not_be_named_and_two_must_be(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    assert served.flows.database().name == "tedarik"
    with pytest.raises(DatabaseNotConfiguredError):
        served.flows.database("nope")
    # The list changes while the server runs, in place.
    more = DatabaseConfig(name="later", type="postgresql", database="tedarik", username="u")
    served.container.settings.databases.append(more)
    assert served.flows.database("later") is more
    with pytest.raises(DatabaseUnsaidError):
        served.flows.database()
    served.container.settings.databases[:] = [more]
    assert served.flows.database().name == "later"


# -- small groups ----------------------------------------------------------------------


def test_a_figure_about_fewer_than_the_least_has_no_number() -> None:
    assert given(Decimal(400), 2, 3) == Given(None, below=3)
    assert given(Decimal(400), 3, 3) == Given(Decimal(400))
    assert given(Decimal(0), 0, 3) == Given(Decimal(0))  # nothing is not a small group
    assert given(None, 0, 3) == Given(None)
    assert given(Decimal(1), 1, 1) == Given(Decimal(1))


async def test_each_kind_of_figure_is_held_back_by_what_it_is_about(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik", least=3)
    await certified(served)
    figures, hidden = await june(served), Given(None, below=3)

    assert figures.least == 3 and figures.counted == Given(Decimal(11))
    assert figures.stock["requested"] == hidden  # 2 stand there
    assert figures.stock["delivered"].value == 4
    assert figures.stock["received"].value == 0
    assert figures.inflow["requested"] == hidden and figures.inflow["stored"].value == 4
    assert figures.outflow["requested"] == hidden and figures.outflow["received"].value == 4
    # A move is told by how many made it, and its median by the same.
    assert figures.transitions["approved", "received"] == hidden
    assert figures.days["approved", "received"] == hidden
    assert figures.transitions["received", "stored"].value == 4
    assert figures.days["received", "stored"].value == 6
    # An amount, by the objects that have a part in it.
    assert figures.amounts["amount"]["requested"] == hidden
    assert figures.amounts["amount"]["delivered"].value == 3800
    # A late share, by the entries judged: 2 in June, 4 in May.
    assert figures.late["received"].share == figures.late["received"].judged == hidden
    may = (await served.flows.read("supply-chain", "tedarik", MAY["from"], MAY["to"])).figures
    assert (may.late["received"].share.value, may.late["received"].judged.value) == (
        Decimal("0.5"),
        4,
    )


async def test_an_amount_is_about_those_with_a_part_in_it_not_all_who_stand_there(
    tmp_path: Path,
) -> None:
    # Three leads have paid; one of their invoices has no date, and is in no amount.
    served = Served(tmp_path, "musteri", least=3)
    served.change("UPDATE `tabSales Invoice` SET posting_date = NULL WHERE name = 'INV-02'")
    await certified(served)
    figures = await june(served)
    assert figures.stock["paid"].value == 3
    assert figures.amounts["billed"]["paid"] == Given(None, below=3)
    assert figures.undated["billed"] == Given(None, below=3)
    assert figures.undated["amount"].value == 0


async def test_an_undated_entry_is_counted_apart_and_held_back_alike(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik", least=2)
    served.change("UPDATE purchase_order SET date_planned = NULL WHERE id = 2")
    await certified(served)
    may = (await served.flows.read("supply-chain", "tedarik", MAY["from"], MAY["to"])).figures
    late = may.late["received"]
    assert late.judged.value == 3 and late.undated == Given(None, below=2)


async def test_todays_states_are_held_back_too_and_say_what_they_lack(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik", least=2)
    orders = SUPPLY.flows["work-orders"]
    await certified(served, orders)
    figures = await june(served, orders)
    assert figures.stock["running"] == Given(None, below=2)
    assert figures.stock["finished"].value == 6 and figures.counted.value == 10
    assert "only today's state" in figures.without and figures.count == 4


async def test_the_figures_are_counted_held_back_or_not(supply: Served) -> None:
    await certified(supply)
    figures = await june(supply)
    # 1 counted; 7 stages stood in, entered and left, and their amounts; 8 moves, each with
    # its median; a late share with what it judged and could not.
    assert figures.count == 1 + 7 * 4 + 8 * 2 + 3


# -- what is done on the server's loop --------------------------------------------------


class Counting(SqlglotFlowCompiler):
    """The compiler, counting what it is asked and where it is asked from."""

    def __init__(self) -> None:
        self.compiled: list[str] = []
        self.threads: set[int] = set()

    def compile(self, flow, schema=None, by="stage"):
        self.compiled.append(flow.digest)
        self.threads.add(threading.get_ident())
        return super().compile(flow, schema, by)


async def test_a_kept_flow_is_compiled_once_and_off_the_loop(supply: Served) -> None:
    await certified(supply)
    # A server beside the command: its own service on the same folder.
    compiler = Counting()
    served = replace(supply.flows, compiler=compiler)

    async def use() -> None:
        await served.read("supply-chain", "tedarik", JUNE["from"], JUNE["to"])
        await served.look("supply-chain", "tedarik")
        await served.fitting("tedarik")

    await asyncio.gather(use(), use())  # two at once make one between them
    assert compiler.compiled == [SUPPLY.flow.digest]
    assert threading.get_ident() not in compiler.threads

    # Another definition of the name is another flow, compiled at its first read and once.
    other = changed(SUPPLY.flow, measures={})
    await certified(supply, other)
    await use()
    await use()
    assert compiler.compiled == [SUPPLY.flow.digest, other.digest]


async def test_the_statements_of_a_flow_no_longer_kept_are_dropped(supply: Served) -> None:
    first = (await certified(supply)).stored
    compiler = Counting()
    served = replace(supply.flows, compiler=compiler)
    await served.look("supply-chain", "tedarik")
    file = supply.folder / f"{first.name}.yaml"
    text = file.read_text()
    file.unlink()
    assert await served.fitting("tedarik") == []
    file.write_text(text)
    await served.look("supply-chain", "tedarik")
    assert compiler.compiled == [SUPPLY.flow.digest] * 2


async def test_no_more_statements_are_kept_than_a_bound(supply: Served) -> None:
    compiler = Counting()
    statements = Statements(compiler, most=2)
    flows = [SUPPLY.flow, SUPPLY.flows["work-orders"], changed(SUPPLY.flow, measures={})]
    for flow in flows:
        await statements.of(flow)
    assert len(statements) == 2 and len(compiler.compiled) == 3
    await statements.of(flows[2])
    assert len(compiler.compiled) == 3
    await statements.of(flows[0])  # the oldest had made room
    assert len(statements) == 2 and len(compiler.compiled) == 4


async def test_the_kept_files_are_read_off_the_loop(supply: Served, monkeypatch) -> None:
    await certified(supply)
    threads, read = [], FileFlowStore._files

    def noting(self: FileFlowStore):
        threads.append(threading.get_ident())
        return read(self)

    monkeypatch.setattr(FileFlowStore, "_files", noting)
    await june(supply)
    await supply.flows.look("supply-chain", "tedarik")
    await supply.flows.fitting("tedarik")
    with pytest.raises(FlowUnknownError):
        await supply.flows.look("nope", "tedarik")
    assert threads and threading.get_ident() not in threads


async def test_a_kept_flow_this_version_cannot_write_is_refused_and_said_to_be_one(
    supply: Served,
) -> None:
    await certified(supply)

    class Stricter(SqlglotFlowCompiler):
        def compile(self, flow, schema=None, by="stage"):
            raise FlowSqlError("amount_total: not something a flow may say")

    served = replace(supply.flows, compiler=Stricter())
    for refused in (
        served.look("supply-chain", "tedarik"),
        served.read("supply-chain", "tedarik", JUNE["from"], JUNE["to"]),
    ):
        with pytest.raises(FlowMisfitError, match="this version") as said:
            await refused
        assert "amount_total" not in str(said.value)
    assert await served.fitting("tedarik") == []


# -- how much is asked at once ---------------------------------------------------------


async def test_no_more_than_a_few_reads_ask_at_once_and_the_next_is_told_it_is_busy(
    supply: Served,
) -> None:
    await certified(supply)
    go, asking = asyncio.Event(), 0

    async def hold(statement: str) -> None:
        nonlocal asking
        asking += 1
        await go.wait()

    supply.factory.before = hold
    flows = replace(supply.flows, wait_seconds=0.05)

    def read():
        return flows.read("supply-chain", "tedarik", JUNE["from"], JUNE["to"])

    running = [asyncio.create_task(read()) for _ in range(READS_AT_ONCE)]
    while asking < READS_AT_ONCE:
        await asyncio.sleep(0.01)
    with pytest.raises(FlowBusyError):
        await read()
    assert asking == READS_AT_ONCE == supply.factory.open
    go.set()
    assert [r.figures.counted.value for r in await asyncio.gather(*running)] == [11] * READS_AT_ONCE
    assert (await read()).figures.counted.value == 11  # and its place is given back


async def test_no_more_than_a_few_look_at_once_beside_the_reads(supply: Served) -> None:
    await certified(supply)
    supply.factory.stalled = {"get_tables"}
    flows = replace(supply.flows, wait_seconds=0.05)

    # The list and one flow share their places, which are not those of the figures.
    asked = [flows.look("supply-chain", "tedarik") for _ in range(LOOKS_AT_ONCE - 1)]
    running = [asyncio.create_task(one) for one in (*asked, flows.fitting("tedarik"))]
    while supply.factory.open < LOOKS_AT_ONCE:
        await asyncio.sleep(0.01)
    for one_more in (flows.look("supply-chain", "tedarik"), flows.fitting("tedarik")):
        with pytest.raises(FlowBusyError):
            await asyncio.wait_for(one_more, 5)
    supply.factory.stalled = set()
    assert (await june(supply)).counted.value == 11
    for task in running:
        task.cancel()
    await asyncio.gather(*running, return_exceptions=True)
    assert supply.factory.open == 0
    assert (await flows.look("supply-chain", "tedarik")).match == "exact"


async def test_a_read_that_fails_gives_its_place_back(supply: Served) -> None:
    await certified(supply)

    async def broken(statement: str) -> None:
        raise RuntimeError

    supply.factory.before = broken
    for _ in range(READS_AT_ONCE + 1):
        with pytest.raises(FlowSourceError):
            await june(supply)
    supply.factory.before = None
    assert (await june(supply)).counted.value == 11


def test_the_bounds_are_small_and_fixed() -> None:
    assert (made.READS_AT_ONCE, made.WAIT_SECONDS) == (2, 5.0)
    assert (made.LOOKS_AT_ONCE, made.QUERY_SECONDS) == (4, 30.0)
    assert moments_of(EVER)["from"] < moments_of(EVER)["to"]
