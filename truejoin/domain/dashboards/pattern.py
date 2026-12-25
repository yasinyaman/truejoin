"""A pattern: what a dashboard over one kind of table is made of.

A pattern knows no table. It names **roles** (the row's id, a date, measures,
dimensions), **metrics** over them, **charts** of those metrics, the
**filters** a reader gets and a **layout**. A profile (``profile.py``) says
which expression of a real database plays each role; what a given set of
bound roles can draw is :func:`usable`.

A pattern is checked whole when it is loaded: a chart that names a metric
nobody defined is refused there, with the place and the name, not when a
dashboard is drawn from it months later.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from truejoin.domain.catalog.localized import LocalizedText

PATTERN_FORMAT = "truejoin-pattern/0"

#: The dashboard grid is twelve wide; four charts in a row leave each three.
MAX_CHARTS_IN_ROW = 4

RoleKind = Literal["id", "date", "measure", "dimension"]
Aggregation = Literal["sum", "avg", "min", "max", "count", "count_distinct"]
NumberFormat = Literal["number", "integer", "money", "percent"]
ChartType = Literal["big_number", "line", "bar", "pie", "table", "change"]
#: The earlier month the last whole one is held against.
Against = Literal["month", "year"]
Grain = Literal["day", "week", "month", "quarter", "year"]

_SLUG = re.compile(r"^[a-z][a-z0-9_]*$")
_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")

#: What each aggregation may be taken of.
_AGG_KINDS: dict[str, tuple[RoleKind, ...]] = {
    "sum": ("measure",),
    "avg": ("measure",),
    "min": ("measure", "date"),
    "max": ("measure", "date"),
    "count": ("id",),
    "count_distinct": ("id", "dimension"),
}
#: The role a chart type needs beside its metrics: its field, and that role's kind.
_CHART_AXIS: dict[str, tuple[str, RoleKind]] = {
    "line": ("x", "date"),
    "bar": ("by", "dimension"),
    "pie": ("by", "dimension"),
    "table": ("by", "dimension"),
}


class PatternError(ValueError):
    """A pattern that does not hold together, or roles it cannot be drawn from."""


def _unknown(place: str, name: str, what: str, known: Iterable[str]) -> PatternError:
    message = f"{place}: '{name}' is no {what}"
    close = difflib.get_close_matches(name, sorted(known), n=1, cutoff=0.6)
    if close:
        message += f" (did you mean '{close[0]}'?)"
    return PatternError(message)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Role(_Strict):
    """Something a table has to supply: a column or an expression of a profile's."""

    kind: RoleKind
    required: bool = False
    description: LocalizedText = Field(default_factory=LocalizedText)

    @model_validator(mode="before")
    @classmethod
    def _plain_texts(cls, data: Any) -> Any:
        return _localized(data, "description")


class Metric(_Strict):
    """One aggregation of one role, the ratio of two other metrics, or another metric
    in one of the two months a change compares."""

    agg: Aggregation | None = None
    of: str | None = None
    ratio: tuple[str, ...] | None = None
    #: Another metric, over whole months only: in the last one (``last``), in the one it is
    #: held against (``before``), or the difference of the two.
    change: str | None = None
    part: Literal["last", "before", "difference"] | None = None
    against: Against | None = None
    format: NumberFormat = "number"
    title: LocalizedText = Field(default_factory=LocalizedText)

    @model_validator(mode="before")
    @classmethod
    def _plain_texts(cls, data: Any) -> Any:
        return _localized(data, "title")

    @model_validator(mode="after")
    def _one_shape(self) -> Metric:
        aggregated = self.agg is not None or self.of is not None
        if self.change is not None:
            if aggregated or self.ratio is not None or not (self.part and self.against):
                raise PatternError("a change names one metric, a part and what it is against")
            return self
        if aggregated == (self.ratio is not None):
            raise PatternError("a metric is either an aggregation (agg, of) or a ratio")
        if aggregated and (self.agg is None or self.of is None):
            raise PatternError("an aggregation needs both agg and of")
        if self.ratio is not None and len(self.ratio) != 2:
            raise PatternError("a ratio is of two metrics")
        return self


class Chart(_Strict):
    """One chart: its metrics, and the role they run along or are broken down by."""

    type: ChartType
    metrics: tuple[str, ...] = Field(min_length=1)
    x: str | None = None
    by: str | None = None
    grain: Grain | None = None
    limit: int | None = Field(default=None, ge=1, le=1000)
    #: May name roles in braces (``{measure_1} by {dimension_1}``): a profile's
    #: own names for them are written in. Empty: the metric's name stands for it.
    title: LocalizedText = Field(default_factory=LocalizedText)

    @model_validator(mode="before")
    @classmethod
    def _plain_texts(cls, data: Any) -> Any:
        return _localized(data, "title")

    @property
    def axis(self) -> str | None:
        """The role this chart runs along or is broken down by, if it has one."""
        return self.x or self.by

    def title_for(self, lang: str, names: Mapping[str, str]) -> str:
        """The title in ``lang`` with each role replaced by its name in ``names``."""
        text = self.title.get(lang)
        return _PLACEHOLDER.sub(lambda m: names.get(m.group(1), m.group(1)), text)


def _localized(data: Any, field: str) -> Any:
    """Let a file write ``title: {en: ..., tr: ...}`` for a ``LocalizedText``."""
    if isinstance(data, dict):
        value = data.get(field)
        if isinstance(value, dict) and "texts" not in value:
            return {**data, field: {"texts": value}}
    return data


@dataclass(frozen=True, slots=True)
class Drawn:
    """What a set of bound roles can draw of a pattern, and what it cannot."""

    metrics: tuple[str, ...]
    layout: tuple[tuple[str, ...], ...]
    filters: tuple[str, ...]
    #: chart -> the unbound roles it would have read.
    dropped: dict[str, tuple[str, ...]]

    @property
    def charts(self) -> tuple[str, ...]:
        return tuple(chart for row in self.layout for chart in row)


class Pattern(_Strict):
    """Roles, metrics, charts, filters and a layout, checked as one thing."""

    format: str
    name: str
    version: str
    title: LocalizedText = Field(default_factory=LocalizedText)
    description: LocalizedText = Field(default_factory=LocalizedText)
    roles: dict[str, Role]
    metrics: dict[str, Metric]
    charts: dict[str, Chart]
    filters: tuple[str, ...] = ()
    layout: tuple[tuple[str, ...], ...]

    @model_validator(mode="before")
    @classmethod
    def _plain_texts(cls, data: Any) -> Any:
        return _localized(_localized(data, "title"), "description")

    @property
    def ref(self) -> str:
        """``name@version``, as a profile names the pattern it was made for."""
        return f"{self.name}@{self.version}"

    @property
    def required_roles(self) -> tuple[str, ...]:
        return tuple(name for name, role in self.roles.items() if role.required)

    def roles_of_metric(self, name: str) -> set[str]:
        """Every role a metric reads, through the metrics a ratio is made of."""
        metric = self.metrics[name]
        if metric.change is not None:
            return {"date"} | self.roles_of_metric(metric.change)
        if metric.ratio is None:
            return {metric.of} if metric.of else set()
        return set().union(*(self.roles_of_metric(part) for part in metric.ratio))

    def roles_of_chart(self, name: str) -> set[str]:
        """Every role a chart reads: its metrics', its axis and its title's."""
        chart = self.charts[name]
        roles = set().union(*(self.roles_of_metric(metric) for metric in chart.metrics))
        if chart.axis:
            roles.add(chart.axis)
        return roles | self._title_roles(chart)

    @staticmethod
    def _title_roles(chart: Chart) -> set[str]:
        return {m for text in chart.title.texts.values() for m in _PLACEHOLDER.findall(text)}

    @model_validator(mode="after")
    def _holds_together(self) -> Pattern:
        if self.format != PATTERN_FORMAT:
            raise PatternError(f"format: this reads {PATTERN_FORMAT}, not '{self.format}'")
        if not _SLUG.match(self.name):
            raise PatternError(f"name: '{self.name}' must be lower-case letters, digits, _")
        for name in (*self.roles, *self.metrics, *self.charts):
            if not _SLUG.match(name):
                raise PatternError(f"'{name}' must be lower-case letters, digits and _")
        self._check_metrics()
        self._check_charts()
        for role in self.filters:
            kind = self._role("filters", role).kind
            if kind not in ("date", "dimension"):
                raise PatternError(f"filters: '{role}' is neither a date nor a dimension")
        self._check_layout()
        return self

    def _role(self, place: str, name: str) -> Role:
        role = self.roles.get(name)
        if role is None:
            raise _unknown(place, name, "role", self.roles)
        return role

    def _check_metrics(self) -> None:
        for name, metric in self.metrics.items():
            if metric.change is not None:
                if metric.change not in self.metrics or self.metrics[metric.change].change:
                    raise _unknown(
                        f"metrics.{name}.change", metric.change, "metric to compare", self.metrics
                    )
                if self._role(f"metrics.{name}", "date").kind != "date":
                    raise PatternError(f"metrics.{name}: a change needs a date")
                continue
            if metric.ratio is not None:
                for part in metric.ratio:
                    if part not in self.metrics:
                        raise _unknown(f"metrics.{name}.ratio", part, "metric", self.metrics)
                continue
            assert metric.agg is not None and metric.of is not None  # _one_shape
            kind = self._role(f"metrics.{name}.of", metric.of).kind
            allowed = _AGG_KINDS[metric.agg]
            if kind not in allowed:
                raise PatternError(
                    f"metrics.{name}: {metric.agg} needs a {' or '.join(allowed)}, "
                    f"and '{metric.of}' is a {kind}"
                )
        for name in self.metrics:
            self._no_cycle(name, ())

    def _no_cycle(self, name: str, seen: tuple[str, ...]) -> None:
        if name in seen:
            raise PatternError(f"metrics: a cycle through {' -> '.join((*seen, name))}")
        for part in self.metrics[name].ratio or ():
            self._no_cycle(part, (*seen, name))

    def _check_charts(self) -> None:
        for name, chart in self.charts.items():
            place = f"charts.{name}"
            for metric in chart.metrics:
                if metric not in self.metrics:
                    raise _unknown(f"{place}.metrics", metric, "metric", self.metrics)
            if chart.type == "change":
                parts = [self.metrics[m] for m in chart.metrics]
                if (
                    [p.part for p in parts] != ["last", "before", "difference"]
                    or len({(p.change, p.against) for p in parts}) != 1
                    or chart.x
                ):
                    raise PatternError(f"{place}: a change shows one metric in two months")
                if chart.by and self._role(f"{place}.by", chart.by).kind != "dimension":
                    raise PatternError(f"{place}.by: '{chart.by}' is not a dimension")
            elif chart.type == "big_number":
                if len(chart.metrics) != 1 or chart.axis:
                    raise PatternError(f"{place}: a big number shows one metric and nothing else")
            else:
                field, kind = _CHART_AXIS[chart.type]
                role = getattr(chart, field)
                if role is None or (chart.x and chart.by):
                    raise PatternError(f"{place}: a {chart.type} chart needs {field}, and only it")
                if self._role(f"{place}.{field}", role).kind != kind:
                    raise PatternError(f"{place}.{field}: '{role}' is not a {kind}")
            for role in self._title_roles(chart):
                self._role(f"{place}.title", role)

    def _check_layout(self) -> None:
        placed: set[str] = set()
        for row in self.layout:
            if not row:
                raise PatternError("layout: an empty row")
            if len(row) > MAX_CHARTS_IN_ROW:
                raise PatternError(f"layout: a row holds at most {MAX_CHARTS_IN_ROW} charts")
            for chart in row:
                if chart not in self.charts:
                    raise _unknown("layout", chart, "chart", self.charts)
                if chart in placed:
                    raise PatternError(f"layout: '{chart}' is placed more than once")
                placed.add(chart)


def usable(pattern: Pattern, bound: Iterable[str]) -> Drawn:
    """What the roles in ``bound`` can draw of ``pattern``.

    A chart is kept when every role it reads is bound; one that is not is
    dropped and listed with the roles it lacked, so the person approving sees
    what the dashboard will not show and why. A row left empty goes with it.

    Raises:
        PatternError: When a required role is not bound, or a bound name is
            no role of the pattern.
    """
    have = set(bound)
    for name in sorted(have - set(pattern.roles)):
        raise _unknown("roles", name, f"role of {pattern.name}", pattern.roles)
    for name in pattern.required_roles:
        if name not in have:
            raise PatternError(f"required role '{name}' of {pattern.name} is not bound")

    dropped: dict[str, tuple[str, ...]] = {}
    layout: list[tuple[str, ...]] = []
    for row in pattern.layout:
        kept = []
        for chart in row:
            lacking = pattern.roles_of_chart(chart) - have
            if lacking:
                dropped[chart] = tuple(r for r in pattern.roles if r in lacking)
            else:
                kept.append(chart)
        if kept:
            layout.append(tuple(kept))
    return Drawn(
        metrics=tuple(m for m in pattern.metrics if pattern.roles_of_metric(m) <= have),
        layout=tuple(layout),
        filters=tuple(role for role in pattern.filters if role in have),
        dropped=dropped,
    )
