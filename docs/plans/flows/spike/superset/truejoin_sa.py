"""Trial only: a DB-API module and a SQLAlchemy 1.4 dialect that read through Truejoin.

Every statement is sent to Truejoin's ``POST /olap/query`` with the caller's key, so the
answer is what that caller may see: row rules, masks and one audit event are Truejoin's.
Not product code: no parameters, no types beyond what the values show, no pooling.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from sqlalchemy import types
from sqlalchemy.engine import default

apilevel = "2.0"
threadsafety = 1
paramstyle = "pyformat"


class Error(Exception):
    pass


class DatabaseError(Error):
    pass


def _call(base: str, key: str, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    request = urllib.request.Request(
        base + path,
        data=None if body is None else json.dumps(body).encode(),
        method=method,
        headers={"X-API-Key": key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - trial, local
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise DatabaseError(f"Truejoin {error.code}: {error.read().decode()[:400]}") from error


def _kind(values: list[Any]) -> str:
    seen = {type(v) for v in values if v is not None}
    if seen <= {bool}:
        return "BOOLEAN"
    if seen <= {int}:
        return "BIGINT"
    if seen <= {int, float}:
        return "FLOAT"
    return "VARCHAR"


class Cursor:
    arraysize = 1

    def __init__(self, base: str, key: str) -> None:
        self._base, self._key = base, key
        self.description: list[tuple[Any, ...]] | None = None
        self.rowcount = -1
        self._rows: list[tuple[Any, ...]] = []

    def execute(self, operation: str, parameters: Any = None) -> None:
        if parameters:
            raise DatabaseError("this trial driver takes no parameters")
        answer = _call(self._base, self._key, "POST", "/olap/query", {"sql": operation})
        columns = answer["columns"]
        rows = answer["rows"]
        self.description = [
            (name, _kind([row.get(name) for row in rows]), None, None, None, None, True)
            for name in columns
        ]
        self._rows = [tuple(row.get(name) for name in columns) for row in rows]
        self.rowcount = len(self._rows)

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._rows.pop(0) if self._rows else None

    def fetchmany(self, size: int | None = None) -> list[tuple[Any, ...]]:
        size = size or self.arraysize
        out, self._rows = self._rows[:size], self._rows[size:]
        return out

    def fetchall(self) -> list[tuple[Any, ...]]:
        out, self._rows = self._rows, []
        return out

    def close(self) -> None:
        pass

    def setinputsizes(self, *_: Any) -> None:
        pass

    def setoutputsize(self, *_: Any) -> None:
        pass


class Connection:
    def __init__(self, base: str, key: str) -> None:
        self.base, self.key = base, key

    def cursor(self) -> Cursor:
        return Cursor(self.base, self.key)

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass

    def close(self) -> None:
        pass


def connect(host: str = "127.0.0.1", port: int = 8000, api_key: str = "", scheme: str = "http", **_: Any) -> Connection:
    return Connection(f"{scheme}://{host}:{port}", api_key)


_TYPES = {"BIGINT": types.BigInteger, "INTEGER": types.Integer, "DOUBLE": types.Float, "FLOAT": types.Float,
          "BOOLEAN": types.Boolean, "DATE": types.Date, "TIMESTAMP": types.DateTime}


class TruejoinDialect(default.DefaultDialect):
    name = "truejoin"
    driver = "rest"
    supports_statement_cache = False
    supports_native_boolean = True
    supports_alter = False
    postfetch_lastrowid = False

    @classmethod
    def dbapi(cls) -> Any:
        import truejoin_sa

        return truejoin_sa

    def create_connect_args(self, url: Any) -> tuple[list[Any], dict[str, Any]]:
        return [], {"host": url.host or "127.0.0.1", "port": url.port or 8000, "api_key": url.password or ""}

    def do_rollback(self, dbapi_connection: Any) -> None:
        pass

    def do_ping(self, dbapi_connection: Any) -> bool:
        cursor = dbapi_connection.cursor()
        cursor.execute("SELECT 1 AS ok")
        return True

    def _raw(self, connection: Any) -> Connection:
        return connection.connection.connection if hasattr(connection.connection, "connection") else connection.connection

    def get_schema_names(self, connection: Any, **_: Any) -> list[str]:
        return ["main"]

    def get_table_names(self, connection: Any, schema: str | None = None, **_: Any) -> list[str]:
        raw = self._raw(connection)
        answer = _call(raw.base, raw.key, "GET", "/olap/sources")
        names: list[str] = []
        for source in answer.get("sources", answer if isinstance(answer, list) else []):
            for table in source.get("tables", []):
                names.append(table["name"] if isinstance(table, dict) else str(table))
        return names

    def get_view_names(self, connection: Any, schema: str | None = None, **_: Any) -> list[str]:
        return []

    def has_table(self, connection: Any, table_name: str, schema: str | None = None, **_: Any) -> bool:
        return table_name in self.get_table_names(connection, schema)

    def get_columns(self, connection: Any, table_name: str, schema: str | None = None, **_: Any) -> list[dict[str, Any]]:
        raw = self._raw(connection)
        answer = _call(raw.base, raw.key, "GET", f"/olap/tables/{table_name}/schema")
        out = []
        for column in answer.get("columns", []):
            kind = str(column.get("type", "VARCHAR")).upper().split("(")[0]
            out.append({"name": column["name"], "type": _TYPES.get(kind, types.String)(), "nullable": True, "default": None})
        return out

    def get_pk_constraint(self, connection: Any, table_name: str, schema: str | None = None, **_: Any) -> dict[str, Any]:
        return {"constrained_columns": [], "name": None}

    def get_foreign_keys(self, connection: Any, table_name: str, schema: str | None = None, **_: Any) -> list[Any]:
        return []

    def get_indexes(self, connection: Any, table_name: str, schema: str | None = None, **_: Any) -> list[Any]:
        return []
