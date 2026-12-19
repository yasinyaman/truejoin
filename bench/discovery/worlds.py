"""Small worlds to read a database's shape from, and a database that speaks their dialect.

A world is a schema and rows written by hand in the dialect of the product it
copies (``schema.sql`` and ``data.sql`` in its folder), the profile that
reads it, and the figures worked out by hand that every way of reading it is
held to (``expected.yaml``).

The unit tests run a world in an in-memory DuckDB: each statement is
transpiled from the world's dialect, so no server is needed. The integration
tests run the same statements untouched on the real engine.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import sqlglot
import yaml

from truejoin.adapters.outbound.dashboards.profile_files import read_profile
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.domain.dashboards.profile import Profile

_SIZED_DOUBLE = re.compile(r"\bDOUBLE\(\d+,\s*\d+\)")


@dataclass(frozen=True)
class World:
    name: str
    dialect: str
    statements: tuple[str, ...]
    tables: tuple[str, ...]
    profile: Profile
    expected: dict[str, Any]


def load_world_from(folder: Path) -> World:
    """The world kept in ``folder``."""
    name = folder.name
    expected = yaml.safe_load((folder / "expected.yaml").read_text(encoding="utf-8"))
    dialect = expected["dialect"]
    statements: list[str] = []
    tables: list[str] = []
    for file in ("schema.sql", "data.sql"):
        for tree in sqlglot.parse((folder / file).read_text(encoding="utf-8"), dialect=dialect):
            if tree is None:
                continue
            statements.append(tree.sql(dialect=dialect))
            if isinstance(tree, sqlglot.exp.Create):
                tables.append(tree.find(sqlglot.exp.Table).name)
    profile = read_profile((folder / "profile.yaml").read_text(encoding="utf-8"), f"{name}/profile")
    assert profile.dialect == dialect, name
    return World(name, dialect, tuple(statements), tuple(tables), profile, expected)


def ident(dialect: str, name: str) -> str:
    """``name`` quoted as ``dialect`` quotes an identifier: MySQL reads "x" as a string."""
    return sqlglot.exp.to_identifier(name, quoted=True).sql(dialect=dialect)


def money(value: Any) -> Decimal | None:
    """A figure as the two-decimal number ``expected.yaml`` writes it."""
    return None if value is None else Decimal(str(value)).quantize(Decimal("0.01"))


class DuckDbSpeaking:
    """A ``SqlReader`` over in-memory DuckDB that takes SQL of another dialect."""

    def __init__(self, dialect: str) -> None:
        self.dialect = dialect
        self._connection = duckdb.connect(":memory:")
        #: Every statement it was asked to run, as asked (in the dialect).
        self.asked: list[str] = []

    @classmethod
    def holding(cls, world: World) -> DuckDbSpeaking:
        database = cls(world.dialect)
        for statement in world.statements:
            database._run(statement)
        database.asked.clear()
        return database

    def _run(self, sql: str) -> duckdb.DuckDBPyConnection:
        self.asked.append(sql)
        translated = sqlglot.transpile(sql, read=self.dialect, write="duckdb")
        assert len(translated) == 1, sql
        # MySQL's DOUBLE(24, 8) is carried over as written, and DuckDB's DOUBLE takes no size.
        return self._connection.execute(_SIZED_DOUBLE.sub("DOUBLE", translated[0]))

    async def execute_query(
        self, query: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        assert not params, "the dashboards code sends no parameters"
        cursor = self._run(query)
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]

    async def scalar(self, query: str) -> Any:
        rows = await self.execute_query(query)
        return next(iter(rows[0].values()))


#: A world's dialect, as the database adapters name the engine.
ENGINE_OF = {"postgres": "postgresql", "mysql": "mysql", "tsql": "mssql", "oracle": "oracle"}


class WorldGateway:
    """A world on DuckDB with the catalog questions a real gateway answers."""

    def __init__(self, world: World, speaking: DuckDbSpeaking | None = None) -> None:
        self.world = world
        self.speaking = speaking or DuckDbSpeaking.holding(world)
        #: Whether the planner "knows" row counts; a database never analysed does not.
        self.analysed = True

    async def execute_query(
        self, query: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        return await self.speaking.execute_query(query, params)

    async def get_tables(self) -> list[str]:
        return list(self.world.tables)

    async def get_table_schema(self, table: str) -> dict[str, Any]:
        if table not in self.world.tables:
            return {"columns": [], "primary_key": None, "foreign_keys": []}
        rows = self.speaking._connection.execute(f'DESCRIBE "{table}"').fetchall()
        keys = [row[0] for row in rows if row[3] == "PRI"]
        declared = self.speaking._connection.execute(
            "SELECT constraint_column_names, referenced_table, referenced_column_names "
            "FROM duckdb_constraints() WHERE constraint_type = 'FOREIGN KEY' AND table_name = ?",
            [table],
        ).fetchall()
        return {
            "columns": [{"name": row[0], "type": row[1]} for row in rows],
            "primary_key": keys[0] if len(keys) == 1 else (keys or None),
            "foreign_keys": [
                {"column": columns[0], "references_table": other, "references_column": to[0]}
                for columns, other, to in declared
                if len(columns) == 1
            ],
        }

    async def row_estimates(self, tables: list[str]) -> dict[str, int | None]:
        if not self.analysed:
            return dict.fromkeys(tables)
        return {
            table: self.speaking._connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[
                0
            ]
            for table in tables
        }

    def quote(self, name: str) -> str:
        return ident(self.world.dialect, name)


class Speaking:
    """A real database behind a gateway, with the same two calls as ``DuckDbSpeaking``."""

    def __init__(self, gateway: Any) -> None:
        self._gateway = gateway

    async def hold(self, world: World) -> None:
        await self.forget(world)
        for statement in world.statements:
            await self._gateway.execute_query(statement)

    async def forget(self, world: World) -> None:
        for table in reversed(world.tables):
            await self._gateway.execute_query(f"DROP TABLE IF EXISTS {ident(world.dialect, table)}")

    async def execute_query(
        self, query: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        return list(await self._gateway.execute_query(query, params))

    async def scalar(self, query: str) -> Any:
        rows = await self.execute_query(query)
        return next(iter(rows[0].values()))


async def check_world(world: World, database: Any) -> None:
    """The profile reads ``world`` as worked out by hand, and each trap is a real one.

    Run on DuckDB by the unit tests and on the real engine by the integration
    tests: the same statements, the same figures.
    """
    dataset = SqlglotDatasetCompiler().compile(world.profile).sql
    q = {name: ident(world.dialect, name) for name in world.profile.roles}
    referee = world.expected["referee"]

    row = (
        await database.execute_query(
            f"SELECT COUNT(*) AS n, COUNT(DISTINCT {q['document_id']}) AS documents, "
            f"SUM({q['measure_1']}) AS m1, SUM({q['measure_2']}) AS m2, "
            f"COUNT(DISTINCT {q['row_id']}) AS distinct_rows FROM ({dataset}) AS q"
        )
    )[0]
    assert row["n"] == row["distinct_rows"] == referee["rows"]
    assert row["documents"] == referee["documents"]
    assert money(row["m1"]) == money(referee["measure_1"])
    assert money(row["m2"]) == money(referee["measure_2"])

    # The headers say the same as the lines, where the documents carry a total at all.
    if "header" in referee:
        assert money(await database.scalar(referee["header"]["sql"])) == money(referee["measure_1"])
        assert referee["header"]["gives"] == referee["measure_1"]

    for dimension, expected in world.expected["by"].items():
        rows = await database.execute_query(
            f"SELECT {q[dimension]} AS k, SUM({q['measure_1']}) AS v "
            f"FROM ({dataset}) AS q GROUP BY {q[dimension]}"
        )
        got = {r["k"]: money(r["v"]) for r in rows}
        assert got == {key: money(value) for key, value in expected.items()}, dimension

    for name, trap in world.expected["traps"].items():
        assert money(await database.scalar(trap["sql"])) == money(trap["gives"]), name
        assert trap["why"] and trap["caught_by"], name


class KeysHidden:
    """A table profiler that does not say which foreign keys the database
    declares: what a schema without any looks like to discovery."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def profile(self, table: str) -> Any:
        return dataclasses.replace(await self._inner.profile(table), references=())
