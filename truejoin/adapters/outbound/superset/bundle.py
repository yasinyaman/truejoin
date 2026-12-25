"""A profile and its pattern as the files Superset's assets import takes.

Pure: no network, no clock but the one passed in. The dataset is a virtual
one (Superset runs the profile's SELECT itself), so nothing is created in the
source database. The bundle holds no database file and no password: it names
a connection Superset already has, by that connection's uuid.
"""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Mapping
from datetime import datetime
from functools import partial
from typing import Any

import yaml

from truejoin.domain.dashboards.identity import Identity, output_column
from truejoin.domain.dashboards.months import in_month
from truejoin.domain.dashboards.pattern import Chart, Pattern
from truejoin.domain.dashboards.plan import metric_currency, metric_name
from truejoin.domain.dashboards.profile import Profile
from truejoin.domain.dashboards.seal import seal_of
from truejoin.ports.dashboard_host import ChartQuery, Publication
from truejoin.ports.dataset_sql import CompiledDataset

#: The profile's dialect, as Superset names the backend of a connection.
BACKENDS = {"postgres": "postgresql", "mysql": "mysql", "tsql": "mssql", "oracle": "oracle"}

_GRID = 12
_COLUMN_TYPES = {"id": "STRING", "date": "DATE", "measure": "NUMERIC", "dimension": "STRING"}
_FORMATS = {"number": "SMART_NUMBER", "integer": ",d", "money": ",.2f", "percent": ".1%"}
_GRAINS = {"day": "P1D", "week": "P1W", "month": "P1M", "quarter": "P3M", "year": "P1Y"}
#: How many of a breakdown's values a chart shows at most, said in its title.
_UP_TO = {"en": "up to", "tr": "en çok"}
_HEIGHTS = {"big_number": 18, "line": 44, "bar": 48, "pie": 48, "table": 48}
#: A change without a breakdown is one row: the month, the earlier one and the difference.
_ONE_ROW_HEIGHT = 24


def build_publication(
    pattern: Pattern,
    profile: Profile,
    dataset: CompiledDataset,
    *,
    database_uuid: str,
    lang: str = "en",
    title: str | None = None,
    variant: str = "",
    units: Mapping[str, str] | None = None,
) -> Publication:
    """Work out everything Superset is to hold for ``profile`` drawn as ``pattern``.

    Raises:
        ProfileError, PatternError: If the profile cannot be drawn as the pattern.
    """
    drawn = profile.drawn(pattern)
    identity = Identity(database_uuid, pattern.name, profile.fact.table, variant)
    names = profile.names(lang)
    quote = lambda name: output_column(profile.dialect, name)  # noqa: E731

    def metric_sql(name: str, when: str = "") -> str:
        """``name`` over the rows of the group, or over those of them that meet ``when``."""
        metric = pattern.metrics[name]
        if metric.change is not None and metric.against is not None:
            last, before = (
                metric_sql(
                    metric.change,
                    in_month(profile.dialect, quote("date"), part, metric.against),
                )
                for part in ("last", "before")
            )
            if metric.part != "difference":
                return last if metric.part == "last" else before
            if pattern.metrics[metric.change].agg in ("sum", "count", "count_distinct"):
                # Nothing sold is a zero; an average of nothing is not.
                last, before = f"COALESCE({last}, 0)", f"COALESCE({before}, 0)"
            return f"{last} - {before}"
        if metric.ratio is not None:
            top, bottom = (metric_sql(part, when) for part in metric.ratio)
            return f"({top}) * 1.0 / NULLIF({bottom}, 0)"
        assert metric.agg is not None and metric.of is not None
        of = f"CASE WHEN {when} THEN {quote(metric.of)} END" if when else quote(metric.of)
        if metric.agg == "count_distinct":
            return f"COUNT(DISTINCT {of})"
        return f"{metric.agg.upper()}({of})"

    titles = {name: role.title for name, role in profile.roles.items()}
    metric_title = partial(metric_name, pattern, titles, lang=lang)

    def currency(name: str) -> dict[str, dict[str, str]]:
        """Superset writes the sign itself from an ISO code, and draws nothing from another word."""
        code = metric_currency(pattern, units or {}, name)
        return {"currency": {"symbol": code, "symbolPosition": "prefix"}} if code else {}

    def chart_title(name: str, chart: Chart) -> str:
        shown = chart.title_for(lang, names) or metric_title(chart.metrics[0])
        if chart.by is None or chart.limit is None:
            return shown
        # The rest is cut without a word on the chart: its title says so.
        return f"{shown} ({_UP_TO.get(lang, _UP_TO['en'])} {chart.limit})"

    dashboard_title = (
        title
        or profile.plan_name
        or f"{pattern.title.get(lang) or pattern.name} · {profile.fact.title.get(lang) or profile.fact.table}"
    )
    certified = profile.status == "certified"
    stamp = f"{pattern.ref} · {profile.digest}"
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
        "description": (
            "Written by Truejoin. Changes made here are noticed, and not written over unless asked."
        ),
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
                **currency(name),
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
            "params": _params(
                chart,
                _FORMATS[pattern.metrics[chart.metrics[0]].format],
                moved=f"COALESCE(ABS({metric_sql(chart.metrics[-1])}), 0)"
                if chart.type == "change"
                else "",
            ),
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

    # A change says which months it is of: a period picked on the page does not move it.
    numbers = {name: number for number, name in enumerate(drawn.charts, start=1)}
    fixed = [numbers[name] for name in drawn.charts if pattern.charts[name].type == "change"]
    filters = [
        _filter(identity, role, names[role], pattern.roles[role].kind, fixed)
        for role in drawn.filters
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
                    (
                        name,
                        files[f"charts/{name}.yaml"]["slice_name"],
                        "one_row"
                        if pattern.charts[name].type == "change" and not pattern.charts[name].by
                        else pattern.charts[name].type,
                    )
                    for name in row
                ]
                for row in drawn.layout
            ],
            numbers,
        ),
        "metadata": {"native_filter_configuration": filters, "cross_filters_enabled": True},
    }

    seal = seal_of(normal_objects(files))
    # The seal travels with the dataset: Superset keeps "extra" as it is given.
    files[f"datasets/{identity.dataset_name}.yaml"]["extra"]["truejoin"] = {"seal": seal}

    return Publication(
        slug=identity.slug,
        title=dashboard_title,
        dashboard_uuid=identity.dashboard,
        dataset_uuid=identity.dataset,
        dataset_name=identity.dataset_name,
        files=files,
        queries=tuple(queries),
        metrics=drawn.metrics,
        metric_sql={name: metric_sql(name) for name in drawn.metrics},
        dropped=dict(drawn.dropped),
        seal=seal,
    )


class SupersetWriter:
    """Implements :class:`truejoin.ports.dashboard_host.PublicationWriter`."""

    write = staticmethod(build_publication)


# -- what of each object carries meaning ------------------------------------
#
# The same three functions reduce what is sent and what Superset gives back,
# so the two can be compared. Left out is what Superset adds or renumbers on
# its own: ids, the datasource a chart's params repeat, a filter's dataset id.

_PARAMS_SUPERSET_ADDS = frozenset({"datasource", "annotation_layers", "slice_id", "dashboards"})
_PLAIN_NODES = frozenset({"ROOT", "GRID", "HEADER", "ROW", "CHART"})


def normal_chart(title: str, viz_type: str, params: dict[str, Any]) -> dict[str, Any]:
    kept = {k: v for k, v in params.items() if k not in _PARAMS_SUPERSET_ADDS}
    return {"title": title, "viz": viz_type, "params": kept}


def normal_dataset(
    sql: str,
    main_dttm_col: str | None,
    columns: list[dict[str, Any]],
    metrics: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "sql": (sql or "").strip(),
        "time": main_dttm_col,
        "columns": sorted(
            [c["column_name"], c.get("verbose_name") or "", bool(c.get("is_dttm"))] for c in columns
        ),
        "metrics": sorted(
            [
                m["metric_name"],
                m["expression"],
                m.get("verbose_name") or "",
                m.get("d3format") or "",
                # Only where there is one: a seal from before this is the same without.
                *([_money(m["currency"])] if m.get("currency") else []),
            ]
            for m in metrics
        ),
    }


def _money(currency: Any) -> list[Any]:
    """Superset gives a metric's currency back as an object, or as its text."""
    held = json.loads(currency) if isinstance(currency, str) else currency
    return [held.get("symbol"), held.get("symbolPosition")]


def normal_dashboard(
    title: str, position: dict[str, Any], metadata: dict[str, Any]
) -> dict[str, Any]:
    rows: list[Any] = []
    for row_id in position.get("GRID_ID", {}).get("children", []):
        row = position.get(row_id, {})
        if row.get("type") != "ROW":
            rows.append(str(row.get("type")))
            continue
        cells: list[Any] = []
        for child_id in row.get("children", []):
            child = position.get(child_id, {})
            meta = child.get("meta", {})
            if child.get("type") == "CHART":
                cells.append([meta.get("uuid"), meta.get("width"), meta.get("height")])
            else:
                cells.append(str(child.get("type")))
        rows.append(cells)
    others = sorted(
        str(node.get("type"))
        for node in position.values()
        if isinstance(node, dict) and node.get("type") not in _PLAIN_NODES
    )
    filters = [
        [
            f.get("id"),
            f.get("name"),
            f.get("filterType"),
            [t.get("column", {}).get("name") for t in f.get("targets", [])],
        ]
        for f in metadata.get("native_filter_configuration", [])
    ]
    return {"title": title, "rows": rows, "others": others, "filters": filters}


def normal_objects(files: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The objects of a bundle, keyed as they are in a seal."""
    objects: dict[str, Any] = {}
    for name, content in files.items():
        if name.startswith("charts/"):
            objects[f"chart/{content['uuid']}"] = normal_chart(
                content["slice_name"], content["viz_type"], content["params"]
            )
        elif name.startswith("datasets/"):
            objects["dataset"] = normal_dataset(
                content["sql"], content["main_dttm_col"], content["columns"], content["metrics"]
            )
        elif name.startswith("dashboards/"):
            objects["dashboard"] = normal_dashboard(
                content["dashboard_title"], content["position"], content["metadata"]
            )
    return objects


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
        "change": "table",
    }[chart.type]


def _params(chart: Chart, number_format: str, moved: str = "") -> dict[str, Any]:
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
    if chart.type == "change" and not chart.by:
        return {
            "viz_type": viz,
            "query_mode": "aggregate",
            "groupby": [],
            "metrics": metrics,
            "show_cell_bars": False,  # one row: a bar in it is of nothing
            "row_limit": 2,  # Superset warns once as many rows come as are let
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
            # Horizontal bars are drawn from the bottom up: ascending puts the highest on top.
            "x_axis_sort_asc": True,
            "xAxisLabelInterval": "0",  # every bar named
            "show_legend": False,
            "y_axis_format": number_format,
            "row_limit": limit,
        }
    if chart.type == "pie":
        return {
            "viz_type": viz,
            "groupby": [chart.by],
            "metric": metrics[0],
            "number_format": number_format,
            # On a line of its own: a long name on the same line cuts the share off.
            "label_type": "template",
            "label_template": "{name}\n{percent}",
            "show_labels_threshold": 0,
            "row_limit": limit,
        }
    return {
        "viz_type": viz,
        "query_mode": "aggregate",
        "groupby": [chart.by],
        "metrics": metrics,
        # What moved most comes first, up or down.
        "timeseries_limit_metric": {
            "expressionType": "SQL",
            "sqlExpression": moved,
            "label": "moved",
            "optionName": "metric_moved",
        }
        if moved
        else metrics[0],
        "order_desc": True,
        "row_limit": limit,
    }


def _filter(
    identity: Identity, role: str, name: str, kind: str, fixed: list[int]
) -> dict[str, Any]:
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
        "scope": {"rootPath": ["ROOT_ID"], "excluded": fixed if time else []},
        "description": "",
    }


def _position(
    identity: Identity,
    title: str,
    rows: list[list[tuple[str, str, str]]],
    numbers: Mapping[str, int],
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
                    # Superset puts its own in; a filter's scope names charts by them.
                    "chartId": numbers[name],
                    # A lone number does not need the whole width of the page.
                    "width": min(_GRID // len(row), 3 if kind == "big_number" else 6)
                    if kind in ("big_number", "one_row")
                    else _GRID // len(row),
                    "height": _ONE_ROW_HEIGHT if kind == "one_row" else _HEIGHTS.get(kind, 48),
                    "sliceName": shown,
                },
            }
    return position
