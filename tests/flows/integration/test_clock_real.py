"""A flow that says its clock on a real PostgreSQL: what each kind of column says is its own."""

import pytest

from bench.discovery.worlds import Speaking
from tests.flows.adapters.test_clock import A_B_C, CASES, HAND, RECORDS
from tests.flows.adapters.test_flow_rules import by_hand, differences, figures_of
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import ask, load_world, moments_of
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow

pytestmark = pytest.mark.integration
SUPPLY = [name for name, case in CASES.items() if case["world"] == "tedarik"]


@pytest.mark.parametrize("name", SUPPLY)
async def test_the_supply_world_by_the_businesss_days(name: str, pg_gateway) -> None:
    case, world = CASES[name], load_world("tedarik")
    flow = changed(world.flow, rules=case.get("rules", {}))
    database = Speaking(pg_gateway)
    await database.hold(world)
    try:
        if "with" in case:
            await pg_gateway.execute_query(case["with"])
        before = await figures_of(world, flow, database)
        if case.get("kept") == "timestamptz":
            kept = await pg_gateway.execute_query(
                "SELECT table_name, column_name FROM information_schema.columns WHERE "
                "data_type = 'timestamp without time zone' AND table_schema = CURRENT_SCHEMA()"
            )
            kept = [one for one in kept if one["table_name"] in world.tables]
            assert kept
            for one in kept:
                table, column = one["table_name"], one["column_name"]
                await pg_gateway.execute_query(
                    f'ALTER TABLE "{table}" ALTER "{column}" TYPE TIMESTAMPTZ '
                    f"USING \"{column}\" AT TIME ZONE 'UTC'"
                )
        world.expected["windows"], world.expected["moments"] = HAND["windows"], HAND["moments"]
        clocked = changed(flow, clock=HAND["clock"])
        after = await figures_of(world, clocked, database)
        assert differences(before, after) == by_hand(case["changes"])
        whole = SqlglotFlowCompiler().compile(clocked).whole
        assert whole is not None
        june = moments_of(HAND["windows"]["june"])
        given = {**june, "at": june["to"]}
        assert await pg_gateway.execute_query(
            whole.query.sql, whole.query.bind({k: given[k] for k in whole.query.takes})
        )
    finally:
        await database.forget(world)


@pytest.mark.parametrize("zones", [False, True])
async def test_records_where_a_time_and_a_day_meet(zones: bool, pg_gateway) -> None:
    kind = "TIMESTAMPTZ" if zones else "TIMESTAMP"
    for name, case in RECORDS.items():
        rows = {
            s: "NULL" if case[s] is None else f"'{case[s]}{'+00' if zones and s != 'b' else ''}'"
            for s in "abc"
        }
        await pg_gateway.execute_query("DROP TABLE IF EXISTS ones")
        await pg_gateway.execute_query(
            f"CREATE TABLE ones (id INTEGER, a {kind}, b DATE, c {kind})"
        )
        await pg_gateway.execute_query(
            f"INSERT INTO ones VALUES (1, {', '.join(rows[s] for s in 'abc')})"
        )
        try:
            clock = {"day": case["zone"], "columns": "UTC"}
            compiled = SqlglotFlowCompiler().compile(Flow.model_validate({**A_B_C, "clock": clock}))
            for figure in ("inflow", "days"):
                if figure in case:
                    window = {key: case[figure][key] for key in ("from", "to")}
                    told = await ask(pg_gateway, compiled.query(figure), **window)
                    assert told == case[figure]["gives"], (name, figure)
        finally:
            await pg_gateway.execute_query("DROP TABLE ones")
