"""A profile and its pattern as the files Superset's assets import takes.

Pure: no network, no clock but the one passed in. The dataset is a virtual
one (Superset runs the profile's SELECT itself), so nothing is created in the
source database. The bundle holds no database file and no password: it names
a connection Superset already has, by that connection's uuid.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime
from typing import Any

import yaml

from truejoin.domain.dashboards.identity import Identity, output_column
from truejoin.domain.dashboards.pattern import Chart, Pattern
from truejoin.domain.dashboards.profile import Profile
from truejoin.ports.dashboard_host import ChartQuery, Publication
from truejoin.ports.dataset_sql import CompiledDataset

#: The profile's dialect, as Superset names the backend of a connection.
BACKENDS = {"postgres": "postgresql", "mysql": "mysql", "tsql": "mssql", "oracle": "oracle"}

_GRID = 12
_COLUMN_TYPES = {"id": "STRING", "date": "DATE", "measure": "NUMERIC", "dimension": "STRING"}
_FORMATS = {"number": "SMART_NUMBER", "integer": ",d", "money": ",.2f", "percent": ".1%"}
_GRAINS = {"day": "P1D", "week": "P1W", "month": "P1M", "quarter": "P3M", "year": "P1Y"}
_HEIGHTS = {"big_number": 18, "line": 44, "bar": 48, "pie": 48, "table": 48}


def build_publication(
    pattern: Pattern,
    profile: Profile,
    dataset: CompiledDataset,
    *,
    database_uuid: str,
    lang: str = "en",
    title: str | None = None,
    variant: str = "",
) -> Publication:
    """Work out everything Superset is to hold for ``profile`` drawn as ``pattern``.

    Raises:
        ProfileError, PatternError: If the profile cannot be drawn as the pattern.
    """
    drawn = profile.drawn(pattern)
    identity = Identity(database_uuid, pattern.name, profile.fact.table, variant)
    names = profile.names(lang)
    quote = lambda name: output_column(profile.dialect, name)  # noqa: E731

    def metric_sql(name: str) -> str:
        metric = pattern.metrics[name]
        if metric.ratio is not None:
            top, bottom = (metric_sql(part) for part in metric.ratio)
            return f"({top}) * 1.0 / NULLIF({bottom}, 0)"
        assert metric.agg is not None and metric.of is not None
        if metric.agg == "count_distinct":
            return f"COUNT(DISTINCT {quote(metric.of)})"
        return f"{metric.agg.upper()}({quote(metric.of)})"

    def metric_title(name: str) -> str:
        # What the profile calls the role comes first: "Orders" says more than "Documents".
        metric = pattern.metrics[name]
        if metric.of and profile.roles[metric.of].title.get(lang):
            return names[metric.of]
        return metric.title.get(lang) or (names.get(metric.of, name) if metric.of else name)

    def chart_title(name: str, chart: Chart) -> str:
        return chart.title_for(lang, names) or metric_title(chart.metrics[0])

    dashboard_title = title or f"{pattern.title.get(lang) or pattern.name} · {profile.fact.table}"
    certified = profile.status == "certified"
    stamp = f"{pattern.ref} · {profile.definition[:12]}"
    files: dict[str, dict[str, Any]] = {}

    files[f"datasets/{identity.dataset_name}.yaml"] = {
        "table_name": identity.dataset_name,
        "schema": None,
        "sql": dataset.sql,
        "uuid": identity.dataset,
        "database_uuid": database_uuid,
        "version": "1.0.0",
        "main_dttm_col": "date" if "date" in profile.roles else None,
        "is_managed_externally": True,
        "extra": {"certification": {"certified_by": "Truejoin", "details": stamp}}
        if certified
        else {},
        "columns": [
            {
                "column_name": role,
                "verbose_name": names[role],
                "type": _COLUMN_TYPES[pattern.roles[role].kind],
                "is_dttm": pattern.roles[role].kind == "date",
                "groupby": pattern.roles[role].kind != "measure",
                "filterable": True,
                "is_active": True,
            }
            for role in profile.roles
        ],
        "metrics": [
            {
                "metric_name": name,
                "verbose_name": metric_title(name),
                "expression": metric_sql(name),
                "d3format": _FORMATS[pattern.metrics[name].format],
            }
            for name in drawn.metrics
        ],
    }

    queries = []
    for name in drawn.charts:
        chart = pattern.charts[name]
        shown = chart_title(name, chart)
        files[f"charts/{name}.yaml"] = {
            "slice_name": shown,
            "viz_type": _viz(chart),
            "uuid": identity.chart(name),
            "version": "1.0.0",
            "dataset_uuid": identity.dataset,
            "is_managed_externally": True,
            "params": _params(chart, _FORMATS[pattern.metrics[chart.metrics[0]].format]),
        }
        queries.append(
            ChartQuery(
                chart=name,
                title=shown,
                metrics=chart.metrics,
                columns=(chart.axis,) if chart.axis and chart.type != "line" else (),
                row_limit=chart.limit,
            )
        )

    filters = [
        _filter(identity, role, names[role], pattern.roles[role].kind) for role in drawn.filters
    ]
    files[f"dashboards/{identity.slug}.yaml"] = {
        "dashboard_title": dashboard_title,
        "slug": identity.slug,
        "uuid": identity.dashboard,
        "version": "1.0.0",
        "published": True,
        "is_managed_externally": True,
        "certified_by": "Truejoin" if certified else "",
        "certification_details": stamp if certified else "",
        "position": _position(
            identity,
            dashboard_title,
            [
                [
                    (name, files[f"charts/{name}.yaml"]["slice_name"], pattern.charts[name].type)
                    for name in row
                ]
                for row in drawn.layout
            ],
        ),
        "metadata": {"native_filter_configuration": filters, "cross_filters_enabled": True},
    }

    return Publication(
        slug=identity.slug,
        title=dashboard_title,
        dashboard_uuid=identity.dashboard,
        dataset_uuid=identity.dataset,
        dataset_name=identity.dataset_name,
        files=files,
        queries=tuple(queries),
        metrics=drawn.metrics,
        dropped=dict(drawn.dropped),
    )


def zipped(publication: Publication, now: datetime) -> bytes:
    """The publication as the zip the import takes."""
    files = {
        "metadata.yaml": {"version": "1.0.0", "type": "assets", "timestamp": now.isoformat()},
        **publication.files,
    }
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(
                f"bundle/{name}", yaml.safe_dump(content, allow_unicode=True, sort_keys=False)
            )
    return raw.getvalue()


def _viz(chart: Chart) -> str:
    return {
        "big_number": "big_number_total",
        "line": "echarts_timeseries_line",
        "bar": "echarts_timeseries_bar",
        "pie": "pie",
        "table": "table",
    }[chart.type]


def _params(chart: Chart, number_format: str) -> dict[str, Any]:
    viz = _viz(chart)
    metrics = list(chart.metrics)
    if chart.type == "big_number":
        return {"viz_type": viz, "metric": metrics[0], "y_axis_format": number_format}
    if chart.type == "line":
        return {
            "viz_type": viz,
            "x_axis": chart.x,
            "time_grain_sqla": _GRAINS[chart.grain or "month"],
            "metrics": metrics,
            "groupby": [],
            "y_axis_format": number_format,
            "row_limit": 10000,
        }
    limit = chart.limit or 50
    if chart.type == "bar":
        return {
            "viz_type": viz,
            "x_axis": chart.by,
            "metrics": metrics,
            "groupby": [],
            "orientation": "horizontal",
            "x_axis_sort": metrics[0],
            "x_axis_sort_asc": False,
            "y_axis_format": number_format,
            "row_limit": limit,
        }
    if chart.type == "pie":
        return {
            "viz_type": viz,
            "groupby": [chart.by],
            "metric": metrics[0],
            "number_format": number_format,
            "row_limit": limit,
        }
    return {
        "viz_type": viz,
        "query_mode": "aggregate",
        "groupby": [chart.by],
        "metrics": metrics,
        "timeseries_limit_metric": metrics[0],
        "order_desc": True,
        "row_limit": limit,
    }


def _filter(identity: Identity, role: str, name: str, kind: str) -> dict[str, Any]:
    time = kind == "date"
    return {
        "id": identity.filter(role),
        "name": name,
        "type": "NATIVE_FILTER",
        "filterType": "filter_time" if time else "filter_select",
        "targets": [{}] if time else [{"column": {"name": role}, "datasetUuid": identity.dataset}],
        "defaultDataMask": {"extraFormData": {}, "filterState": {}},
        "controlValues": {"enableEmptyFilter": False}
        if time
        else {
            "multiSelect": True,
            "enableEmptyFilter": False,
            "inverseSelection": False,
            "searchAllOptions": False,
        },
        "cascadeParentIds": [],
        "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
        "description": "",
    }


def _position(
    identity: Identity, title: str, rows: list[list[tuple[str, str, str]]]
) -> dict[str, Any]:
    """The 12-wide grid. Every child names its parents, or the page drops it."""
    position: dict[str, Any] = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
        "GRID_ID": {"id": "GRID_ID", "type": "GRID", "children": [], "parents": ["ROOT_ID"]},
        "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": title}},
    }
    for index, row in enumerate(rows):
        row_id = f"ROW-{index}"
        position["GRID_ID"]["children"].append(row_id)
        position[row_id] = {
            "id": row_id,
            "type": "ROW",
            "children": [],
            "parents": ["ROOT_ID", "GRID_ID"],
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }
        for name, shown, kind in row:
            chart_id = f"CHART-{name}"
            position[row_id]["children"].append(chart_id)
            position[chart_id] = {
                "id": chart_id,
                "type": "CHART",
                "children": [],
                "parents": ["ROOT_ID", "GRID_ID", row_id],
                "meta": {
                    "uuid": identity.chart(name),
                    "chartId": 1,
                    # A lone number does not need the whole width of the page.
                    "width": min(_GRID // len(row), 3)
                    if kind == "big_number"
                    else _GRID // len(row),
                    "height": _HEIGHTS[kind],
                    "sliceName": shown,
                },
            }
    return position
