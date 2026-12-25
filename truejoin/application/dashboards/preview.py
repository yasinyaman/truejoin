"""What a dashboard will show, worked out at the source before it is published.

The charts, their titles and their figures are those the publication would
have (the same writer makes them); each is one aggregate the source answers,
the longest lists cut short. Nothing is certified and nothing is written. A
chart that cannot be read in time is left without figures: the preview says
what it can and holds nobody up.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from truejoin.application.dashboards.service import Dashboards
from truejoin.domain.dashboards.checks import CheckReport
from truejoin.domain.dashboards.identity import output_column
from truejoin.domain.dashboards.plan import metric_currency, metric_name
from truejoin.domain.dashboards.profile import Profile
from truejoin.ports.database import SqlReader

#: For all the charts together: the person is waiting.
PREVIEW_SECONDS = 20.0
#: Bars and table rows shown of a breakdown; a share shows every part.
PREVIEW_ROWS = 5
PIE_ROWS = 50

#: The first day of a date's period, by dialect; a week begins on Monday.
_PERIOD = {
    "postgres": {
        g: f"DATE_TRUNC('{g}', {{0}})" for g in ("day", "week", "month", "quarter", "year")
    },
    "mysql": {
        "day": "DATE({0})",
        # Days since a Monday.
        "week": "DATE_SUB(DATE({0}), INTERVAL MOD(DATEDIFF({0}, '1900-01-01'), 7) DAY)",
        "month": "DATE_SUB(DATE({0}), INTERVAL (DAYOFMONTH({0}) - 1) DAY)",
        "quarter": "DATE_SUB(DATE_SUB(DATE({0}), INTERVAL (DAYOFMONTH({0}) - 1) DAY), "
        "INTERVAL MOD(MONTH({0}) - 1, 3) MONTH)",
        "year": "DATE_SUB(DATE({0}), INTERVAL (DAYOFYEAR({0}) - 1) DAY)",
    },
    "tsql": {
        "day": "DATEADD(day, DATEDIFF(day, 0, {0}), 0)",
        "week": "DATEADD(day, DATEDIFF(day, 0, {0}) / 7 * 7, 0)",
        "month": "DATEADD(month, DATEDIFF(month, 0, {0}), 0)",
        "quarter": "DATEADD(quarter, DATEDIFF(quarter, 0, {0}), 0)",
        "year": "DATEADD(year, DATEDIFF(year, 0, {0}), 0)",
    },
    "oracle": {
        "day": "TRUNC({0})",
        "week": "TRUNC({0}, 'IW')",
        "month": "TRUNC({0}, 'MM')",
        "quarter": "TRUNC({0}, 'Q')",
        "year": "TRUNC({0}, 'YYYY')",
    },
}


@dataclass(frozen=True, slots=True)
class Figure:
    """One metric of a chart: what it is called and, for money, its currency."""

    title: str
    currency: str


@dataclass(frozen=True, slots=True)
class ShownChart:
    name: str
    title: str
    type: str
    figures: tuple[Figure, ...]
    #: (what it is of, the value of each figure); one, unnamed, for a big number.
    points: tuple[tuple[Any, tuple[Any, ...]], ...] = ()
    #: Whether the dashboard shows more than ``points``.
    more: bool = False
    #: False when the source did not answer: ``points`` is then empty.
    read: bool = True


@dataclass(frozen=True, slots=True)
class Preview:
    title: str
    rows: tuple[tuple[ShownChart, ...], ...]


async def preview(
    dashboards: Dashboards, source: SqlReader, profile: Profile, report: CheckReport, lang: str
) -> Preview:
    """The dashboard ``profile`` makes, with the source's own figures.

    Raises:
        ProfileError, PatternError, DatasetSqlError: When it makes none.
    """
    pattern = dashboards.pattern_of(profile)
    dataset = dashboards.compiler.compile(profile)
    units = report.units
    made = dashboards.writer.write(
        pattern, profile, dataset, database_uuid="preview", lang=lang, units=units
    )
    titles = {name: role.title for name, role in profile.roles.items()}
    asked = {query.chart: query for query in made.queries}
    date = output_column(profile.dialect, "date")
    until = time.monotonic() + PREVIEW_SECONDS

    async def ask(sql: str) -> list[dict[str, Any]] | None:
        try:
            left = max(until - time.monotonic(), 0)
            rows = await asyncio.wait_for(source.execute_query(sql), left)
        except Exception:  # the source refused or was slow: this chart goes without
            return None
        return [{str(key).lower(): value for key, value in row.items()} for row in rows]

    def select(metrics: tuple[str, ...], by: str | None = None, where: str = "") -> str:
        columns = [f"{made.metric_sql[m]} AS tj_m{i}" for i, m in enumerate(metrics)]
        if by:
            columns.insert(0, f"{by} AS tj_by")
        grouped = f" GROUP BY {by}" if by else ""
        return f"SELECT {', '.join(columns)} FROM ({dataset.sql}) q{where}{grouped}"

    totals = tuple(made.metrics)
    summed = await ask(select(totals)) if totals else None
    whole = {m: summed[0][f"tj_m{i}"] for i, m in enumerate(totals)} if summed else {}

    async def shown(name: str) -> ShownChart:
        chart, metrics = pattern.charts[name], asked[name].metrics
        figures = tuple(
            Figure(metric_name(pattern, titles, m, lang), metric_currency(pattern, units, m))
            for m in metrics
        )
        limit = None
        rows: list[dict[str, Any]] | None
        if chart.type == "change" and not chart.by:
            rows = [{f"tj_m{i}": whole[m] for i, m in enumerate(metrics)}] if whole else None
        elif chart.type == "big_number":
            rows = [{"tj_m0": whole[metrics[0]]}] if whole else None
        elif chart.type == "line":
            period = _PERIOD[profile.dialect][chart.grain or "month"].format(date)
            rows = await ask(
                f"{select(metrics, period, f' WHERE {date} IS NOT NULL')} ORDER BY {period}"
            )
        else:
            limit = PIE_ROWS if chart.type == "pie" else PREVIEW_ROWS
            by = output_column(profile.dialect, chart.by or "")
            cut = f"LIMIT {limit + 1}"
            if profile.dialect != "mysql":
                cut = f"OFFSET 0 ROWS FETCH NEXT {limit + 1} ROWS ONLY"
            order = f"COALESCE({made.metric_sql[metrics[0]]}, 0)"
            if chart.type == "change":  # what moved most, up or down
                order = f"COALESCE(ABS({made.metric_sql[metrics[-1]]}), 0)"
            rows = await ask(f"{select(metrics, by)} ORDER BY {order} DESC, {by} {cut}")
        points = tuple(
            (row.get("tj_by"), tuple(row[f"tj_m{i}"] for i in range(len(metrics))))
            for row in (rows or [])[:limit]
        )
        return ShownChart(
            name=name,
            title=asked[name].title,
            type=chart.type,
            figures=figures,
            points=points,
            more=limit is not None and len(rows or []) > limit,
            read=rows is not None,
        )

    layout = profile.drawn(pattern).layout
    return Preview(
        made.title, tuple([tuple([await shown(name) for name in row]) for row in layout])
    )
