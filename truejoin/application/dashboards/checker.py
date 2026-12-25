"""Checks a profile against its own data, by asking the source database.

Every question is one SELECT that the source answers in one row: counts and
sums are worked out where the rows are, and no row is brought here. A profile
with five million lines costs the source three aggregate queries, not a copy.
"""

from __future__ import annotations

import asyncio
import datetime as dt
from collections.abc import Mapping
from decimal import Decimal
from functools import partial
from typing import Any

from truejoin.domain.dashboards.checks import (
    HEADER_TOLERANCE,
    LABEL_NULLS_WARN,
    CheckReport,
    CheckResult,
    share,
    within_tolerance,
)
from truejoin.domain.dashboards.identity import output_column
from truejoin.domain.dashboards.profile import Profile
from truejoin.ports.database import SqlReader
from truejoin.ports.dataset_sql import DatasetSqlCompiler, TableFacts

#: How long one question may take before the check gives up on it.
DEFAULT_TIMEOUT_SECONDS = 60.0

_HEADER = "tj_header"


class ProfileChecker:
    """Asks the source what a profile's dataset looks like, and judges the answers."""

    def __init__(
        self,
        compiler: DatasetSqlCompiler,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._compiler = compiler
        self._timeout = timeout_seconds

    async def check(
        self,
        profile: Profile,
        source: SqlReader,
        schema: Mapping[str, TableFacts] | None = None,
    ) -> CheckReport:
        """Run every check ``profile`` gives enough to run.

        Raises:
            DatasetSqlError: If the profile cannot be written as SQL at all.
        """
        results: list[CheckResult] = []
        results += await self._shape(profile, source, schema)
        results += await self._header(profile, source, schema)
        results += await self._excluded(profile, source, schema)
        return CheckReport(tuple(results))

    # -- one row about the dataset as published ---------------------------

    async def units(
        self, profile: Profile, source: SqlReader, schema: Mapping[str, TableFacts] | None = None
    ) -> dict[str, str]:
        """What each measure is counted in, as :attr:`CheckReport.units`, and nothing else."""
        if not any(role.unit for role in profile.roles.values()):
            return {}
        return CheckReport(tuple(await self._shape(profile, source, schema))).units

    async def _shape(
        self, profile: Profile, source: SqlReader, schema: Mapping[str, TableFacts] | None
    ) -> list[CheckResult]:
        units = {f"tj_unit_{n}": r.unit for n, r in profile.roles.items() if r.unit}
        dataset = self._compiler.compile(profile, schema, extra=units)
        q = partial(output_column, profile.dialect)
        dimensions = [n for n in profile.roles if n.startswith("dimension_")]

        asked = ["COUNT(*) AS n"]
        if "row_id" in profile.roles:
            asked.append(f"COUNT(DISTINCT {q('row_id')}) AS distinct_rows")
        if "date" in profile.roles:
            asked += [
                f"MIN({q('date')}) AS first_date",
                f"MAX({q('date')}) AS last_date",
                f"SUM(CASE WHEN {q('date')} IS NULL THEN 1 ELSE 0 END) AS no_date",
            ]
        asked += [f"SUM(CASE WHEN {q(d)} IS NULL THEN 1 ELSE 0 END) AS no_{d}" for d in dimensions]
        asked += [f"COUNT(DISTINCT {q(u)}) AS {u}" for u in units]
        asked += [f"MIN({q(u)}) AS {u}_is" for u in units]
        row = await self._one(source, f"SELECT {', '.join(asked)} FROM ({dataset.sql}) q")

        rows = int(row["n"] or 0)
        if rows == 0:
            return [CheckResult("has_rows", "stop", "The profile selects no rows", {"rows": 0})]
        results = [CheckResult("has_rows", "pass", f"{rows} rows", {"rows": rows})]

        if "row_id" in profile.roles:
            distinct = int(row["distinct_rows"] or 0)
            detail = {"rows": rows, "distinct": distinct, "unproven_joins": dataset.unproven_joins}
            if distinct == rows:
                results.append(CheckResult("grain_unique", "pass", "One row per row_id", detail))
            else:
                suspects = ", ".join(dataset.unproven_joins) or "none named"
                results.append(
                    CheckResult(
                        "grain_unique",
                        "stop",
                        f"{rows} rows but {distinct} distinct row_id: a join repeats rows "
                        f"(joins not shown to reach one row: {suspects})",
                        detail,
                    )
                )

        if "date" in profile.roles:
            results.append(_date_range(row, rows))
        for dimension in dimensions:
            results.append(_label_nulls(dimension, int(row[f"no_{dimension}"] or 0), rows))
        for column in units:
            role = column.removeprefix("tj_unit_")
            count = int(row[column] or 0)
            if count > 1:
                results.append(
                    CheckResult(
                        "unit_mixed",
                        "stop",
                        f"{role} adds up {count} different units",
                        {"units": count},
                        subject=role,
                    )
                )
            else:
                results.append(
                    CheckResult(
                        "unit_mixed",
                        "pass",
                        f"{role} is in one unit",
                        {"unit": row[f"{column}_is"]},
                        subject=role,
                    )
                )
        return results

    # -- the lines against what their documents say -----------------------

    async def _header(
        self, profile: Profile, source: SqlReader, schema: Mapping[str, TableFacts] | None
    ) -> list[CheckResult]:
        needed = {"document_id", "measure_1"}
        if profile.header is None or not needed <= set(profile.roles):
            return []
        dataset = self._compiler.compile(profile, schema, extra={_HEADER: profile.header.total})
        q = partial(output_column, profile.dialect)
        # A document's total is the same on each of its lines: take it once.
        row = await self._one(
            source,
            # Plain words such as "lines" are reserved somewhere: MariaDB refuses that one.
            f"SELECT SUM(d.line_sum) AS line_sum, SUM(d.doc_sum) AS doc_sum FROM ("
            f"SELECT SUM({q('measure_1')}) AS line_sum, MAX({q(_HEADER)}) AS doc_sum "
            f"FROM ({dataset.sql}) q GROUP BY {q('document_id')}) d",
        )
        lines, header = _decimal(row["line_sum"]), _decimal(row["doc_sum"])
        detail = {"lines": str(lines), "header": str(header)}
        if within_tolerance(lines, header):
            return [
                CheckResult(
                    "header_matches_lines", "pass", "The lines add up to their documents", detail
                )
            ]
        return [
            CheckResult(
                "header_matches_lines",
                "stop",
                f"The lines add up to {lines} but their documents say {header} "
                f"(more than {HEADER_TOLERANCE:%} apart): a rate, a sign or a condition is off",
                detail,
            )
        ]

    # -- what each condition leaves out ------------------------------------

    async def _excluded(
        self, profile: Profile, source: SqlReader, schema: Mapping[str, TableFacts] | None
    ) -> list[CheckResult]:
        if not profile.filters:
            return []
        keeps = {
            f"tj_keep_{i}": f"CASE WHEN {f.expr} THEN 1 ELSE 0 END"
            for i, f in enumerate(profile.filters)
        }
        dataset = self._compiler.compile(profile, schema, extra=keeps, filtered=False)
        q = partial(output_column, profile.dialect)
        measured = "measure_1" in profile.roles
        asked = ["COUNT(*) AS n"]
        if measured:
            asked.append(f"SUM({q('measure_1')}) AS amount")
        for keep in keeps:
            asked.append(f"SUM(1 - {q(keep)}) AS out_{keep}")
            if measured:
                asked.append(
                    f"SUM(CASE WHEN {q(keep)} = 0 THEN {q('measure_1')} ELSE 0 END) AS amt_{keep}"
                )
        row = await self._one(source, f"SELECT {', '.join(asked)} FROM ({dataset.sql}) q")

        rows = _decimal(row["n"])
        amount = _decimal(row["amount"]) if measured else Decimal(0)
        results = []
        for index, keep in enumerate(keeps):
            out = _decimal(row[f"out_{keep}"])
            detail: dict[str, Any] = {
                "condition": profile.filters[index].expr,
                "rows_out": int(out),
                "rows": int(rows),
                "share_of_rows": _text(share(out, rows)),
            }
            message = f"leaves out {int(out)} of {int(rows)} rows"
            if measured:
                amount_out = _decimal(row[f"amt_{keep}"])
                detail["amount_out"] = str(amount_out)
                detail["share_of_amount"] = _text(share(amount_out, amount))
                message += f" and {amount_out} of {amount} of measure_1"
            results.append(
                CheckResult(
                    "excluded_share",
                    "info",
                    f"'{profile.filters[index].expr}' {message}",
                    detail,
                    subject=f"filters[{index}]",
                )
            )
        return results

    async def _one(self, source: SqlReader, sql: str) -> dict[str, Any]:
        rows = await asyncio.wait_for(source.execute_query(sql), self._timeout)
        # Oracle and others hand column names back in their own case.
        return {str(key).lower(): value for key, value in rows[0].items()}


def _decimal(value: Any) -> Decimal:
    """A figure as the source gave it, without the zeros its column type pads with."""
    if value is None:
        return Decimal(0)
    number = Decimal(str(value))
    return number.quantize(Decimal(1)) if number == number.to_integral() else number.normalize()


def _text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _day(value: Any) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _date_range(row: Mapping[str, Any], rows: int) -> CheckResult:
    missing = int(row["no_date"] or 0)
    first, last = _day(row["first_date"]), _day(row["last_date"])
    detail = {
        "first": first.isoformat() if first else None,
        "last": last.isoformat() if last else None,
        "without_date": missing,
    }
    if missing == rows:
        return CheckResult("date_range", "stop", "No row has a date", detail)
    if missing:
        return CheckResult(
            "date_range",
            "warn",
            f"{missing} of {rows} rows have no date and will be on no chart over time",
            detail,
        )
    return CheckResult("date_range", "info", f"From {detail['first']} to {detail['last']}", detail)


def _label_nulls(dimension: str, missing: int, rows: int) -> CheckResult:
    part = share(Decimal(missing), Decimal(rows)) or Decimal(0)
    detail = {"without_label": missing, "rows": rows, "share": str(part)}
    if missing == 0:
        return CheckResult("label_nulls", "pass", f"{dimension} names every row", detail, dimension)
    outcome = "warn" if part > LABEL_NULLS_WARN else "info"
    return CheckResult(
        "label_nulls",
        outcome,  # type: ignore[arg-type]
        f"{missing} of {rows} rows have no {dimension}",
        detail,
        dimension,
    )
