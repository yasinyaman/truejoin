"""PostgreSQL adapter against a real server."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest

from truejoin.adapters.outbound.db.factory import DatabaseFactory
from truejoin.application.settings import DatabaseConfig
from truejoin.ports.database import DatabaseGateway

pytestmark = pytest.mark.integration


async def test_introspection(pg_gateway: DatabaseGateway) -> None:
    assert "users" in await pg_gateway.get_tables()
    schema = await pg_gateway.get_table_schema("users")
    names = [c["name"] for c in schema["columns"]]
    assert names[:4] == ["id", "username", "zip", "active"]
    assert schema["primary_key"] == "id"


async def test_crud_round_trip(pg_gateway: DatabaseGateway) -> None:
    rows, total = await pg_gateway.select("users", sort=[("id", "asc")])
    assert total == 3 and [r["username"] for r in rows] == ["alice", "bob", "carol"]

    created = await pg_gateway.insert("users", {"username": "dave", "zip": "007"})
    assert created["id"] == 4 and created["zip"] == "007"

    same = await pg_gateway.update("users", {"id": 4}, {"username": "dave"})
    assert same is not None and same["username"] == "dave"
    assert await pg_gateway.update("users", {"id": 999}, {"username": "x"}) is None

    assert (await pg_gateway.select_by_id("users", {"id": 4}))["zip"] == "007"
    assert await pg_gateway.delete("users", {"id": 4}) is True
    assert await pg_gateway.delete("users", {"id": 4}) is False


async def test_filters_are_typed_not_guessed(pg_gateway: DatabaseGateway) -> None:
    # A text column compared with a text value: no int coercion, no DataError.
    rows, total = await pg_gateway.select("users", filters=[("zip", "eq", "00123")])
    assert total == 1 and rows[0]["username"] == "alice"
    rows, _ = await pg_gateway.select("users", filters=[("active", "eq", False)])
    assert [r["username"] for r in rows] == ["bob"]
    rows, _ = await pg_gateway.select("users", filters=[("zip", "is_null", True)])
    assert [r["username"] for r in rows] == ["carol"]
    rows, _ = await pg_gateway.select("users", filters=[("username", "like", "%a%")])
    assert {r["username"] for r in rows} == {"alice", "carol"}


async def test_named_parameters(pg_gateway: DatabaseGateway) -> None:
    rows = await pg_gateway.execute_query(
        "SELECT username FROM users WHERE zip = :zip OR id = :id::int OR id = :id",
        {"zip": "90210", "id": 1},
    )
    assert {r["username"] for r in rows} == {"alice", "bob"}
    rows = await pg_gateway.execute_query(
        "SELECT 'a:b' AS lit, ':zip' AS s WHERE 1 = :one", {"one": 1}
    )
    assert rows == [{"lit": "a:b", "s": ":zip"}]
    with pytest.raises(ValueError, match="Missing value"):
        await pg_gateway.execute_query("SELECT :missing", {})


async def test_row_estimates_after_analyze(pg_gateway: DatabaseGateway) -> None:
    await pg_gateway.execute_query("ANALYZE users")
    estimates = await pg_gateway.row_estimates(["users", "does_not_exist"])
    assert estimates["users"] == 3
    assert estimates["does_not_exist"] is None


async def test_stream_select_batches_and_limit(pg_gateway: DatabaseGateway) -> None:
    batches = [
        b
        async for b in pg_gateway.stream_select(
            "users", ["id", "username"], sort=[("id", "asc")], batch_size=2
        )
    ]
    assert [len(b) for b in batches] == [2, 1]
    assert [r["username"] for b in batches for r in b] == ["alice", "bob", "carol"]
    assert set(batches[0][0]) == {"id", "username"}
    limited = [
        b
        async for b in pg_gateway.stream_select(
            "users",
            filters=[("active", "eq", True)],
            sort=[("id", "desc")],
            batch_size=10,
            limit=1,
            statement_timeout_ms=5_000,
        )
    ]
    assert [r["username"] for b in limited for r in b] == ["carol"]
    # The pooled connection is back in a clean state (transaction closed).
    assert (await pg_gateway.execute_query("SELECT COUNT(*) AS n FROM users"))[0]["n"] == 3


# Throwaway credentials of a role that may only read, made and dropped by the tests below.
READER = "warp_reader"
READER_PASSWORD = "Warp_Integr4tion!"

_KEYED_TABLES = (
    "CREATE TABLE orders (id SERIAL PRIMARY KEY, "
    "user_id INTEGER NOT NULL REFERENCES users (id), total NUMERIC(10, 2))",
    "CREATE TABLE price_list (region VARCHAR(8), sku VARCHAR(8), PRIMARY KEY (region, sku))",
    "CREATE TABLE order_lines (id SERIAL PRIMARY KEY, order_id INTEGER REFERENCES orders (id), "
    "region VARCHAR(8), sku VARCHAR(8), "
    "CONSTRAINT order_lines_price FOREIGN KEY (region, sku) REFERENCES price_list (region, sku))",
    "CREATE SCHEMA warp_other",
    "CREATE TABLE warp_other.warehouses (id SERIAL PRIMARY KEY)",
    "CREATE TABLE shipments (id SERIAL PRIMARY KEY, "
    "warehouse_id INTEGER REFERENCES warp_other.warehouses (id))",
)
_DROP_KEYED_TABLES = (
    "DROP TABLE IF EXISTS shipments, order_lines, price_list, orders",
    "DROP SCHEMA IF EXISTS warp_other CASCADE",
)


@asynccontextmanager
async def _keyed_tables(owner: DatabaseGateway) -> AsyncIterator[None]:
    """Tables with keys of every shape beside ``users``, gone again afterwards.

    Dropped before as well as after: ``users`` is dropped by the next test's
    fixture, which a child table left behind would refuse.
    """
    for statement in (*_DROP_KEYED_TABLES, *_KEYED_TABLES):
        await owner.execute_query(statement)
    try:
        yield
    finally:
        for statement in _DROP_KEYED_TABLES:
            await owner.execute_query(statement)


@asynccontextmanager
async def _reader(owner: DatabaseGateway, config: DatabaseConfig) -> AsyncIterator[DatabaseGateway]:
    """A gateway signed in as a role that holds SELECT on the tables and nothing else."""
    exists = await owner.execute_query(f"SELECT 1 FROM pg_roles WHERE rolname = '{READER}'")
    if not exists:
        await owner.execute_query(f"CREATE ROLE {READER} LOGIN PASSWORD '{READER_PASSWORD}'")
    await owner.execute_query(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READER}")
    gateway = DatabaseFactory.create(
        config.model_copy(update={"username": READER, "password": READER_PASSWORD})
    )
    await gateway.connect()
    try:
        yield gateway
    finally:
        await gateway.disconnect()
        await owner.execute_query(f"DROP OWNED BY {READER}")
        await owner.execute_query(f"DROP ROLE {READER}")


def _keys(schema: dict) -> list[tuple[str, str, str]]:
    return sorted(
        (fk["column"], fk["references_table"], fk["references_column"])
        for fk in schema["foreign_keys"]
    )


async def test_a_role_that_may_only_read_sees_the_keys(
    pg_gateway: DatabaseGateway, postgres_config: DatabaseConfig
) -> None:
    """information_schema shows a constraint to the table's owner and to roles with a
    privilege beyond SELECT, so the read-only account a deployment should use saw no
    primary key and no foreign key at all."""
    async with _keyed_tables(pg_gateway), _reader(pg_gateway, postgres_config) as reader:
        for table in ("orders", "order_lines", "price_list"):
            as_owner = await pg_gateway.get_table_schema(table)
            as_reader = await reader.get_table_schema(table)
            assert as_reader["primary_key"] == as_owner["primary_key"]
            assert _keys(as_reader) == _keys(as_owner)
        orders = await reader.get_table_schema("orders")
        assert orders["primary_key"] == "id"
        assert _keys(orders) == [("user_id", "users", "id")]


async def test_a_composite_key_pairs_its_columns_in_order(pg_gateway: DatabaseGateway) -> None:
    """Two columns referencing two columns are two pairs, not the four of a cross join."""
    async with _keyed_tables(pg_gateway):
        lines = await pg_gateway.get_table_schema("order_lines")
        assert _keys(lines) == [
            ("order_id", "orders", "id"),
            ("region", "price_list", "region"),
            ("sku", "price_list", "sku"),
        ]
        names = {fk["column"]: fk["constraint_name"] for fk in lines["foreign_keys"]}
        assert names["region"] == names["sku"] == "order_lines_price"
        assert (await pg_gateway.get_table_schema("price_list"))["primary_key"] == ["region", "sku"]


async def test_a_key_into_another_schema_is_not_reported(pg_gateway: DatabaseGateway) -> None:
    """The gateway serves one schema: a key to a table outside it names nothing it can
    join to, and a bare name could be taken for a table of the same name inside it."""
    async with _keyed_tables(pg_gateway):
        assert (await pg_gateway.get_table_schema("shipments"))["foreign_keys"] == []


HOSTILE = 'Sales Order"; DROP TABLE users; --'


async def test_a_table_the_database_reports_is_read_whatever_its_name(
    pg_gateway: DatabaseGateway,
) -> None:
    """A name with a space, or with the quote and a statement inside it, is one the
    database itself reported: it is read as that table, and nothing in it runs."""
    quoted = '"' + HOSTILE.replace('"', '""') + '"'
    await pg_gateway.execute_query(f"DROP TABLE IF EXISTS {quoted}")
    await pg_gateway.execute_query(f'CREATE TABLE {quoted} (id INTEGER, "net total" NUMERIC)')
    await pg_gateway.execute_query(f"INSERT INTO {quoted} VALUES (1, 10), (2, 5)")
    try:
        # Not yet reported to this gateway: refused before any SQL is sent.
        with pytest.raises(ValueError, match="Invalid SQL identifier"):
            await pg_gateway.select(HOSTILE)

        assert HOSTILE in await pg_gateway.get_tables()
        schema = await pg_gateway.get_table_schema(HOSTILE)
        assert [c["name"] for c in schema["columns"]] == ["id", "net total"]

        rows, total = await pg_gateway.select(
            HOSTILE, columns=["id", "net total"], sort=[("net total", "asc")]
        )
        assert total == 2 and [r["id"] for r in rows] == [2, 1]
        streamed = [row async for batch in pg_gateway.stream_select(HOSTILE) for row in batch]
        assert len(streamed) == 2

        # The statement inside the name did not run.
        assert (await pg_gateway.select("users"))[1] == 3
        # A name the database did not report is still refused.
        with pytest.raises(ValueError, match="Invalid SQL identifier"):
            await pg_gateway.select('users"; DROP TABLE users; --')
    finally:
        await pg_gateway.execute_query(f"DROP TABLE IF EXISTS {quoted}")
