"""Profiles tables with aggregate queries the source database answers.

One query per table (a few for a very wide one) asks, for every column at
once, how many rows are empty, how many different values there are and the
range of numbers and dates. For a table over the row limit the figures come
from its first rows, which costs a bounded read however big the table is.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import Counter
from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Any

from truejoin.adapters.outbound.db.base import DatabaseAdapter
from truejoin.adapters.outbound.db.dialect import Dialect, dialect_or_generic
from truejoin.domain.dashboards.formulas import Formula
from truejoin.domain.dashboards.questions import sql_literal
from truejoin.domain.dashboards.table_profile import (
    ColumnProfile,
    Reference,
    TableProfile,
    ValueCount,
    kind_of,
)
from truejoin.domain.gateway.samples import is_pii_column
from truejoin.ports.database import DatabaseGateway
from truejoin.ports.table_profiler import LinesAgainstDocuments, TableProfileError

logger = logging.getLogger(__name__)

DEFAULT_MAX_ROWS = 100_000
DEFAULT_TIMEOUT_SECONDS = 30.0
#: Columns asked about in one statement: a table of 300 columns takes five.
COLUMNS_PER_QUERY = 60
#: Pairs of a line amount and a document total compared in one statement.
PAIRS_PER_QUERY = 40

_COUNTED = frozenset({"integer", "number", "date", "datetime", "text", "boolean"})
_RANGED = frozenset({"integer", "number", "date", "datetime"})


class SqlTableProfiler:
    """Implements :class:`truejoin.ports.table_profiler.TableProfiler`."""

    def __init__(
        self,
        gateway: DatabaseGateway,
        db_type: str | Dialect,
        schema: str = "",
        *,
        max_rows: int = DEFAULT_MAX_ROWS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        pii_patterns: Sequence[str] | None = None,
        quote: Callable[[str], str] | None = None,
    ) -> None:
        self._gateway = gateway
        self._dialect = dialect_or_generic(db_type)
        self._schema = schema
        self._max_rows = max_rows
        self._timeout = timeout_seconds
        self._pii = pii_patterns
        self._quote_with = quote

    # -- the port ---------------------------------------------------------

    async def tables(self) -> dict[str, int | None]:
        names = await self._gateway.get_tables()
        estimates = await self._gateway.row_estimates(list(names))
        return {name: estimates.get(name) for name in names}

    async def outline(self, table: str) -> TableProfile:
        schema = await self._gateway.get_table_schema(table)
        if not schema.get("columns"):
            raise TableProfileError(f"no table '{table}' to profile")
        estimate = (await self._gateway.row_estimates([table])).get(table)
        key = schema.get("primary_key")
        return TableProfile(
            table=table,
            rows_estimate=estimate,
            rows_read=0,
            sampled=False,
            columns=tuple(
                ColumnProfile(
                    name=column["name"],
                    kind=kind_of(str(column.get("type") or ""), column.get("scale")),
                    db_type=str(column.get("type") or ""),
                    personal=is_pii_column(column["name"], self._pii),
                )
                for column in schema["columns"]
            ),
            primary_key=(key,) if isinstance(key, str) else tuple(key or ()),
            references=tuple(
                Reference(fk["column"], fk["references_table"], fk["references_column"])
                for fk in schema.get("foreign_keys") or ()
                if fk.get("column") and fk.get("references_table")
            ),
        )

    async def profile(self, table: str) -> TableProfile:
        outline = await self.outline(table)
        source = self._rows_of(table)
        notes: list[str] = []
        figures: dict[str, dict[str, Any]] = {}
        rows_read: int | None = None

        columns = list(outline.columns)
        for start in range(0, len(columns), COLUMNS_PER_QUERY):
            chunk = columns[start : start + COLUMNS_PER_QUERY]
            asked = ["COUNT(*) AS n"]
            for index, column in enumerate(chunk):
                quoted = self._quote(column.name)
                if column.kind not in _COUNTED:
                    asked.append(f"COUNT({quoted}) AS f{index}")
                    continue
                asked.append(f"COUNT({quoted}) AS f{index}")
                asked.append(f"COUNT(DISTINCT {quoted}) AS d{index}")
                if column.kind in _RANGED and not column.personal:
                    asked.append(f"MIN({quoted}) AS lo{index}")
                    asked.append(f"MAX({quoted}) AS hi{index}")
            try:
                row = await self._one(f"SELECT {', '.join(asked)} FROM ({source}) q")
            except TableProfileError as error:
                if start == 0:
                    raise
                notes.append(f"columns {start + 1} to {start + len(chunk)}: {error}")
                continue
            rows_read = int(row["n"] or 0)
            for index, column in enumerate(chunk):
                figures[column.name] = {
                    "nulls": rows_read - int(row.get(f"f{index}") or 0),
                    "distinct": _int(row.get(f"d{index}")),
                    "minimum": row.get(f"lo{index}"),
                    "maximum": row.get(f"hi{index}"),
                }

        assert rows_read is not None  # the first chunk either answered or raised
        sampled = rows_read >= self._max_rows
        if sampled:
            notes.append(f"figures are from the first {rows_read} rows")
        return TableProfile(
            table=table,
            rows_estimate=outline.rows_estimate,
            rows_read=rows_read,
            sampled=sampled,
            columns=tuple(
                ColumnProfile(
                    name=column.name,
                    kind=column.kind,
                    db_type=column.db_type,
                    personal=column.personal,
                    **figures.get(column.name, {}),
                )
                for column in outline.columns
            ),
            primary_key=outline.primary_key,
            references=outline.references,
            notes=tuple(notes),
        )

    async def values(self, table: str, column: str, limit: int = 12) -> tuple[ValueCount, ...]:
        if is_pii_column(column, self._pii):
            raise TableProfileError(f"'{column}' looks personal: its values are not read")
        quoted = self._quote(column)
        counted = (
            f"SELECT {quoted} AS v, COUNT(*) AS n FROM ({self._rows_of(table)}) q GROUP BY {quoted}"
        )
        rows = await self._ask(
            self._dialect.order_and_limit(f"{counted} ORDER BY n DESC, v", limit)
        )
        return tuple(
            ValueCount(row.get("v"), int(row.get("n") or 0)) for row in map(_lower_keys, rows)
        )

    async def missing_from(self, table: str, column: str, other: str, key: str) -> tuple[int, int]:
        mine, theirs = self._quote(column), self._quote(key)
        row = await self._one(
            f"SELECT COUNT(*) AS n, SUM(CASE WHEN p.k IS NULL THEN 1 ELSE 0 END) AS missing "
            f"FROM (SELECT DISTINCT {mine} AS v FROM ({self._rows_of(table)}) q "
            f"WHERE {mine} IS NOT NULL) x "
            f"LEFT JOIN (SELECT {theirs} AS k FROM {self._named(other)}) p ON p.k = x.v"
        )
        return int(row.get("n") or 0), int(row.get("missing") or 0)

    async def lines_add_up(
        self,
        lines: str,
        link: str,
        amounts: Sequence[str],
        document: str,
        key: str,
        totals: Sequence[str],
        only: tuple[str, Any] | None = None,
    ) -> LinesAgainstDocuments:
        worked = {amount: self._quote(amount) for amount in amounts}
        found = await self._add_up(lines, link, worked, document, key, totals, only, None)
        return found.get(None, LinesAgainstDocuments(0, {}, {}))

    async def formulas_add_up(
        self,
        lines: str,
        link: str,
        formulas: Sequence[Formula],
        document: str,
        key: str,
        totals: Sequence[str],
    ) -> LinesAgainstDocuments:
        worked = {formula.label: formula.sql(self._quote) for formula in formulas}
        found = await self._add_up(lines, link, worked, document, key, totals, None, None)
        return found.get(None, LinesAgainstDocuments(0, {}, {}))

    async def formulas_add_up_by(
        self,
        lines: str,
        link: str,
        formulas: Sequence[Formula],
        document: str,
        key: str,
        totals: Sequence[str],
        by: str,
    ) -> dict[Any, LinesAgainstDocuments]:
        if is_pii_column(by, self._pii):
            raise TableProfileError(f"'{by}' looks personal: its values are not read")
        worked = {formula.label: formula.sql(self._quote) for formula in formulas}
        return await self._add_up(lines, link, worked, document, key, totals, None, by)

    async def _add_up(
        self,
        lines: str,
        link: str,
        worked: dict[str, str],
        document: str,
        key: str,
        totals: Sequence[str],
        only: tuple[str, Any] | None,
        by: str | None,
    ) -> dict[Any, LinesAgainstDocuments]:
        """Each worked amount added up per document (and per value of ``by``) and
        compared with each total: one answer per value of ``by``, or under None."""
        amounts = list(worked)
        added = ", ".join(f"SUM({worked[a]}) AS a{i}" for i, a in enumerate(amounts))
        kept = f" WHERE {self._quote(only[0])} = {sql_literal(only[1])}" if only else ""
        kind = f", {self._quote(by)}" if by else ""
        per_document = (
            f"SELECT {self._quote(link)} AS k{kind}{' AS v' if by else ''}, {added} "
            f"FROM ({self._rows_of(lines)}) q{kept} "
            f"GROUP BY {self._quote(link)}{kind}"
        )
        pairs = [(i, j) for i in range(len(amounts)) for j in range(len(totals))]
        counted: dict[Any, int] = {}
        sums: dict[Any, dict[str, Decimal]] = {}
        agreeing: dict[Any, dict[tuple[str, str], int]] = {}
        telling: dict[Any, dict[tuple[str, str], tuple[int, int]]] = {}
        for start in range(0, max(len(pairs), 1), PAIRS_PER_QUERY):
            asked = ["s.v AS v"] if by else []
            asked += ["COUNT(*) AS n"]
            asked += [f"SUM(s.a{i}) AS t{i}" for i in range(len(amounts))] if start == 0 else []
            for i, j in pairs[start : start + PAIRS_PER_QUERY]:
                total = f"h.{self._quote(totals[j])}"
                near = f"ABS(s.a{i} - {total}) <= 0.01 + 0.005 * ABS({total})"
                asked.append(f"SUM(CASE WHEN {near} THEN 1 ELSE 0 END) AS p{i}_{j}")
                asked.append(f"SUM(CASE WHEN {total} <> 0 THEN 1 ELSE 0 END) AS z{i}_{j}")
                asked.append(
                    f"SUM(CASE WHEN {total} <> 0 AND {near} THEN 1 ELSE 0 END) AS y{i}_{j}"
                )
            sql = (
                f"SELECT {', '.join(asked)} FROM ({per_document}) s "
                f"JOIN {self._named(document)} h ON h.{self._quote(key)} = s.k"
            )
            if by:
                rows = [_lower_keys(row) for row in await self._ask(f"{sql} GROUP BY s.v")]
            else:
                rows = [await self._one(sql)]
            for row in rows:
                value = row.get("v") if by else None
                counted[value] = int(row.get("n") or 0)
                if start == 0:
                    sums[value] = {
                        a: Decimal(str(row.get(f"t{i}") or 0)) for i, a in enumerate(amounts)
                    }
                for i, j in pairs[start : start + PAIRS_PER_QUERY]:
                    pair = (amounts[i], totals[j])
                    agreeing.setdefault(value, {})[pair] = int(row.get(f"p{i}_{j}") or 0)
                    telling.setdefault(value, {})[pair] = (
                        int(row.get(f"z{i}_{j}") or 0),
                        int(row.get(f"y{i}_{j}") or 0),
                    )
        return {
            value: LinesAgainstDocuments(
                counted[value],
                agreeing.get(value, {}),
                sums.get(value, {}),
                telling.get(value, {}),
            )
            for value in counted
        }

    async def lines_add_up_by(
        self,
        lines: str,
        link: str,
        amount: str,
        document: str,
        key: str,
        total: str,
        by: str,
    ) -> dict[Any, tuple[int, int]]:
        if is_pii_column(by, self._pii):
            raise TableProfileError(f"'{by}' looks personal: its values are not read")
        kind = self._quote(by)
        said = f"h.{self._quote(total)}"
        rows = await self._ask(
            f"SELECT s.v AS v, COUNT(*) AS n, "
            f"SUM(CASE WHEN ABS(s.a - {said}) <= 0.01 + 0.005 * ABS({said}) THEN 1 ELSE 0 END) AS agreeing "
            f"FROM (SELECT {self._quote(link)} AS k, {kind} AS v, SUM({self._quote(amount)}) AS a "
            f"FROM ({self._rows_of(lines)}) q GROUP BY {self._quote(link)}, {kind}) s "
            f"JOIN {self._named(document)} h ON h.{self._quote(key)} = s.k GROUP BY s.v"
        )
        return {
            row.get("v"): (int(row.get("n") or 0), int(row.get("agreeing") or 0))
            for row in map(_lower_keys, rows)
        }

    async def totals_related(
        self, table: str, one: str, other: str, rates: Sequence[str]
    ) -> dict[str, tuple[int, int, int]]:
        a, b = self._quote(one), self._quote(other)
        apart = f"ABS({a} - {b}) > 0.01 + 0.005 * ABS({b})"
        near = f"<= 0.01 + 0.005 * ABS({b})"
        asked = [f"SUM(CASE WHEN {apart} THEN 1 ELSE 0 END) AS apart"]
        for index, rate in enumerate(rates):
            r = self._quote(rate)
            asked += [
                f"SUM(CASE WHEN {apart} AND ABS({a} * {r} - {b}) {near} THEN 1 ELSE 0 END) AS x{index}",
                f"SUM(CASE WHEN {apart} AND {r} <> 0 AND ABS({a} / NULLIF({r}, 0) - {b}) {near} "
                f"THEN 1 ELSE 0 END) AS d{index}",
            ]
        row = await self._one(f"SELECT {', '.join(asked)} FROM ({self._rows_of(table)}) q")
        differing = int(row.get("apart") or 0)
        return {
            rate: (differing, int(row.get(f"x{i}") or 0), int(row.get(f"d{i}") or 0))
            for i, rate in enumerate(rates)
        }

    async def ranges_by(
        self, table: str, by: str, columns: Sequence[str], limit: int = 12
    ) -> dict[Any, tuple[int, dict[str, tuple[Any, Any]]]]:
        if is_pii_column(by, self._pii):
            raise TableProfileError(f"'{by}' looks personal: its values are not read")
        kind = self._quote(by)
        asked = [f"{kind} AS v", "COUNT(*) AS n"]
        for index, column in enumerate(columns):
            asked += [
                f"MIN({self._quote(column)}) AS lo{index}",
                f"MAX({self._quote(column)}) AS hi{index}",
            ]
        grouped = f"SELECT {', '.join(asked)} FROM ({self._rows_of(table)}) q GROUP BY {kind}"
        rows = await self._ask(self._dialect.order_and_limit(f"{grouped} ORDER BY n DESC", limit))
        return {
            row.get("v"): (
                int(row.get("n") or 0),
                {c: (row.get(f"lo{i}"), row.get(f"hi{i}")) for i, c in enumerate(columns)},
            )
            for row in map(_lower_keys, rows)
        }

    async def amounts_where_filled(
        self, table: str, column: str, amounts: Sequence[str]
    ) -> tuple[int, dict[str, Decimal]]:
        marked = self._quote(column)
        asked = ["COUNT(*) AS n"] + [
            f"SUM(ABS({self._quote(amount)})) AS a{index}" for index, amount in enumerate(amounts)
        ]
        row = await self._one(
            f"SELECT {', '.join(asked)} FROM ({self._rows_of(table)}) q WHERE {marked} IS NOT NULL"
        )
        return int(row.get("n") or 0), {
            amount: Decimal(str(row.get(f"a{index}") or 0)) for index, amount in enumerate(amounts)
        }

    async def products_match(
        self, table: str, factors: Sequence[str], amounts: Sequence[str]
    ) -> tuple[int, dict[tuple[str, str, str], int]]:
        triples = [
            (one, other, amount)
            for i, one in enumerate(factors)
            for other in factors[i + 1 :]
            for amount in amounts
        ]
        found: dict[tuple[str, str, str], int] = {}
        rows = 0
        for start in range(0, max(len(triples), 1), PAIRS_PER_QUERY):
            asked = ["COUNT(*) AS n"]
            for index, (one, other, amount) in enumerate(triples[start : start + PAIRS_PER_QUERY]):
                a = self._quote(amount)
                asked.append(
                    f"SUM(CASE WHEN {a} <> 0 AND ABS({self._quote(one)} * {self._quote(other)} - {a}) "
                    f"<= 0.01 + 0.005 * ABS({a}) THEN 1 ELSE 0 END) AS m{index}"
                )
            row = await self._one(f"SELECT {', '.join(asked)} FROM ({self._rows_of(table)}) q")
            rows = int(row.get("n") or 0)
            for index, triple in enumerate(triples[start : start + PAIRS_PER_QUERY]):
                found[triple] = int(row.get(f"m{index}") or 0)
        return rows, found

    async def json_keys(self, table: str, column: str, limit: int = 50) -> tuple[str, ...]:
        if is_pii_column(column, self._pii):
            raise TableProfileError(f"'{column}' looks personal: its values are not read")
        quoted = self._quote(column)
        text = "CHAR" if self._dialect.name == "mysql" else "VARCHAR(4000)"
        rows = await self._ask(
            self._dialect.sample_select(
                f"(SELECT CAST({quoted} AS {text}) AS v FROM {self._named(table)} "
                f"WHERE {quoted} IS NOT NULL) q",
                limit,
            )
        )
        seen: Counter[str] = Counter()
        for row in map(_lower_keys, rows):
            try:
                value = json.loads(row.get("v") or "null")
            except ValueError:
                continue
            if isinstance(value, dict):
                seen.update(str(key) for key in value)
        return tuple(key for key, _ in seen.most_common())

    # -- inside -----------------------------------------------------------

    def _quote(self, name: str) -> str:
        if self._quote_with is not None:
            return self._quote_with(name)
        # Through the adapter when there is a real one: it knows the names its
        # database reported (a table with a space in its name).
        if isinstance(self._gateway, DatabaseAdapter):
            return self._gateway.quote_identifier(name)
        return self._dialect.quote(name)

    def _named(self, table: str) -> str:
        try:
            qualified = self._quote(table)
            if self._dialect.schema_qualified and self._schema:
                qualified = f"{self._quote(self._schema)}.{qualified}"
        except ValueError as error:
            raise TableProfileError(f"'{table}' cannot be named safely: {error}") from None
        return qualified

    def _rows_of(self, table: str) -> str:
        """A SELECT of at most ``max_rows`` rows of ``table``."""
        return self._dialect.sample_select(self._named(table), self._max_rows)

    async def _ask(self, sql: str) -> list[dict[str, Any]]:
        try:
            return list(await asyncio.wait_for(self._gateway.execute_query(sql), self._timeout))
        except TimeoutError:
            raise TableProfileError(f"no answer within {self._timeout:g} s") from None
        except ValueError as error:
            raise TableProfileError(str(error)) from None
        except Exception as error:  # a driver's own error: its text may quote the statement
            logger.debug("profiling query failed: %s", error)
            raise TableProfileError(f"the database refused ({type(error).__name__})") from None

    async def _one(self, sql: str) -> dict[str, Any]:
        rows = await self._ask(sql)
        return _lower_keys(rows[0]) if rows else {"n": 0}


def _lower_keys(row: dict[str, Any]) -> dict[str, Any]:
    # Oracle hands column names back in upper case.
    return {str(key).lower(): value for key, value in row.items()}


def _int(value: Any) -> int | None:
    return None if value is None else int(value)
