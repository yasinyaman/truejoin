"""A flow that says its clock: a database kept in UTC read by a business's days.

Held to figures worked out by hand before the code (``spike/time-zone/hand.yaml``): of the two
worlds whole, and of single records where a time and a day meet and where clocks change.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.flows.adapters.test_flow_rules import by_hand, differences, figures_of
from tests.flows.adapters.test_places import WORLD_FLOWS
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import (
    BindingDuckDb,
    FlowWorld,
    ask,
    history_as_apart,
    load_world,
    moments_of,
    speaking,
    whole_as_apart,
)
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow, FlowError

HAND: dict[str, Any] = yaml.safe_load(
    (Path(__file__).parents[3] / "docs/plans/flows/spike/time-zone/hand.yaml").read_text("utf-8")
)
CASES, RECORDS = HAND["cases"], HAND["records"]
compiler = SqlglotFlowCompiler()

A_B_C = {
    "format": "truejoin-flow/0", "name": "abc", "dialect": "postgres", "follows": "one",
    "objects": {"one": {"table": "ones", "key": "id"}},
    "stages": [{"id": s, "object": "one", "kind": "milestones", "at": s} for s in "abc"],
}  # fmt: skip


def held(world: FlowWorld, zones: bool) -> BindingDuckDb:
    """The world's rows; with ``zones`` every time says its time zone too, and the connection
    that reads them goes by a third one."""
    if not zones:
        return BindingDuckDb.holding(world)
    told = [re.sub(r"\bTIMESTAMP\b", "TIMESTAMPTZ", one) for one in world.statements]
    assert told != list(world.statements)
    database = BindingDuckDb(world.dialect)
    database._connection.execute("SET TimeZone = 'UTC'")
    for statement in told:
        database._run(statement)
    database._connection.execute("SET TimeZone = 'Asia/Tokyo'")
    return database


@pytest.mark.parametrize("name", CASES)
async def test_a_world_kept_in_utc_gives_the_figures_of_the_businesss_days(name: str) -> None:
    case = CASES[name]
    world = load_world(case["world"])
    flow = changed(world.flow, dialect="postgres", rules=case.get("rules", {}))
    database = held(world, zones=False)
    if "with" in case:
        database._run(case["with"])
    speaking(database, "postgres")
    before = await figures_of(world, flow, database)
    if case.get("kept") == "timestamptz":
        database = held(world, zones=True)
    world.expected["windows"], world.expected["moments"] = HAND["windows"], HAND["moments"]
    clocked = changed(flow, clock=HAND["clock"])
    after = await figures_of(world, clocked, database)
    assert differences(before, after) == by_hand(case["changes"])
    assert sum(len(names) for names in after.values()) > 60

    # In one statement and in a history, as each figure by itself.
    compiled = compiler.compile(clocked)
    june = HAND["windows"]["june"]
    assert await whole_as_apart(database, compiled, at=june["to"], **june) > 0
    end = moments_of(june)["to"]
    weeks = [(datetime(2026, 6, 10), datetime(2026, 6, 17)), (datetime(2026, 6, 17), end)]
    assert await history_as_apart(database, clocked, weeks)


@pytest.mark.parametrize("name", RECORDS)
async def test_one_record_where_a_time_and_a_day_meet_or_clocks_change(name: str) -> None:
    case = RECORDS[name]
    database = BindingDuckDb("postgres")
    written = ", ".join("NULL" if case[s] is None else f"'{case[s]}'" for s in "abc")
    database._run("CREATE TABLE ones (id INTEGER, a TIMESTAMP, b DATE, c TIMESTAMP)")
    database._run(f"INSERT INTO ones VALUES (1, {written})")
    flow = Flow.model_validate({**A_B_C, "clock": {"day": case["zone"], "columns": "UTC"}})
    compiled = compiler.compile(flow)
    for figure in ("inflow", "days"):
        if figure in case:
            window = {key: case[figure][key] for key in ("from", "to")}
            assert await ask(database, compiled.query(figure), **window) == case[figure]["gives"]


@pytest.mark.parametrize(("world", "name"), WORLD_FLOWS)
def test_a_flow_that_says_none_is_written_and_known_as_before(world: str, name: str) -> None:
    flow = load_world(world).flows[name]
    compiled = compiler.compile(flow)
    texts = " ".join(query.sql for query in compiled.queries.values())
    assert "PG_TYPEOF" not in texts and "TIME ZONE" not in texts and "clock" not in texts
    assert changed(flow, clock=None).digest == flow.digest


def test_the_clock_is_part_of_the_definition_and_bound_never_written() -> None:
    flow = load_world("tedarik").flow
    clocked = changed(flow, clock=HAND["clock"])
    other = changed(flow, clock={"day": "Europe/Istanbul", "columns": "Europe/Istanbul"})
    assert len({flow.digest, clocked.digest, other.digest}) == 3
    query = compiler.compile(clocked).query("stock")
    assert "Istanbul" not in query.sql
    assert query.values["clock_day"] == "Europe/Istanbul" and query.values["clock_columns"] == "UTC"


@pytest.mark.parametrize("zone", ["UTC+3", "Istanbul", "Europe/Nowhere", "../etc/passwd", "EST5EDT4,M3", "", "Europe/Istanbul\n"])  # fmt: skip
@pytest.mark.parametrize("which", ["day", "columns"])
def test_what_is_no_time_zone_is_refused(zone: str, which: str) -> None:
    with pytest.raises(ValueError, match="no time zone"):
        Flow.model_validate({**A_B_C, "clock": {**HAND["clock"], which: zone}})


def test_a_clock_is_said_whole() -> None:
    for clock in ({"day": "UTC"}, {"columns": "UTC"}, {**HAND["clock"], "offset": 3}):
        with pytest.raises(ValueError):
            Flow.model_validate({**A_B_C, "clock": clock})


@pytest.mark.parametrize("dialect", ["mysql", "tsql", "oracle"])
def test_another_engines_flow_cannot_say_one_yet(dialect: str) -> None:
    with pytest.raises((FlowError, ValueError), match="cannot say one yet"):
        Flow.model_validate({**A_B_C, "dialect": dialect, "clock": HAND["clock"]})


def test_a_flow_of_todays_states_has_none_to_say() -> None:
    today = load_world("tedarik").flows["work-orders"]
    with pytest.raises(ValueError, match="reads no date"):
        changed(today, clock=HAND["clock"])
