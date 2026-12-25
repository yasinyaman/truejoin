"""A plan: which questions a dashboard answers, out of what its profile can (ADR 18).

A plan names kinds of question, metrics, breakdowns and grains. It holds no
expression, so it defines nothing: what is read stays the profile's, and so
does the certification. Applied to the profile's pattern it gives another
pattern with the same roles and metrics and its own charts, which is checked
whole like any other.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from truejoin.domain.catalog.localized import LocalizedText
from truejoin.domain.dashboards.pattern import (
    Against,
    Chart,
    ChartType,
    Grain,
    Pattern,
    PatternError,
)

Kind = Literal["total", "trend", "ranking", "share", "change", "detail"]

#: More charts than this is a report, not a dashboard.
MAX_CHARTS = 12
#: The rows a ranking shows: a bar chart's, a table's.
BAR_LIMIT = 15
TABLE_LIMIT = 10
DETAIL_LIMIT = 50

# "#" and "/" mark a trial's and a copy's address (publishing.py): a name may not hold them.
_NAME = re.compile(r"[^\x00-\x1f#/]*")
_ISO_CURRENCY = re.compile(r"[A-Z]{3}")
_LANGUAGES = ("en", "tr")
_GRAIN_WORDS: dict[str, dict[Grain, str]] = {
    "en": {"day": "day", "week": "week", "month": "month", "quarter": "quarter", "year": "year"},
    "tr": {
        "day": "Günlük",
        "week": "Haftalık",
        "month": "Aylık",
        "quarter": "Üç aylık",
        "year": "Yıllık",
    },
}


#: What a change shows of its metric, in the order its chart takes them.
_PARTS: tuple[Literal["last", "before", "difference"], ...] = ("last", "before", "difference")
_EARLIER: dict[str, dict[Against, str]] = {
    "en": {"year": "the same month a year before", "month": "the month before"},
    "tr": {"year": "geçen yılın aynı ayı", "month": "önceki ay"},
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Need(_Strict):
    """One question the dashboard answers, and what it is drawn as."""

    kind: Kind
    #: Metrics of the pattern; one, but for ``detail``.
    metrics: tuple[str, ...] = Field(min_length=1)
    #: The role it is broken down by.
    by: str | None = None
    grain: Grain | None = None
    #: For a change: the earlier month the last whole one is held against.
    against: Against | None = None
    #: For a ranking of many values, which a bar chart cannot hold.
    as_table: bool = False

    @model_validator(mode="after")
    def _one_shape(self) -> Need:
        if self.kind != "detail" and len(self.metrics) != 1:
            raise PatternError(f"a {self.kind} is of one metric")
        if self.kind != "change" and (self.by is not None) != (
            self.kind in ("ranking", "share", "detail")
        ):
            raise PatternError(f"a {self.kind} {'takes no' if self.by else 'needs a'} breakdown")
        if (self.grain is not None) != (self.kind == "trend"):
            raise PatternError(f"a {self.kind} {'takes no' if self.grain else 'needs a'} grain")
        if (self.against is not None) != (self.kind == "change"):
            raise PatternError(f"a {self.kind} is {'not ' if self.against else ''}against a month")
        return self

    @property
    def chart_name(self) -> str:
        what = "all" if self.kind == "detail" else self.metrics[0]
        return "_".join(p for p in (self.kind, what, self.by or self.grain, self.against) if p)


class Plan(_Strict):
    """The questions of one dashboard. No needs: the pattern's own charts."""

    #: Tells two dashboards over one table apart, and titles this one.
    name: str = Field(default="", max_length=60)
    needs: tuple[Need, ...] = Field(default=(), max_length=MAX_CHARTS)

    @field_validator("name")
    @classmethod
    def _plain_name(cls, name: str) -> str:
        name = name.strip()
        if not _NAME.fullmatch(name):
            raise ValueError("a plan's name holds no '#', no '/' and no control character")
        return name

    @model_validator(mode="after")
    def _each_once(self) -> Plan:
        names = [need.chart_name for need in self.needs]
        if len(set(names)) != len(names):
            raise PatternError("a plan asks each question once")
        return self


def metric_name(
    pattern: Pattern, titles: Mapping[str, LocalizedText], metric: str, lang: str
) -> str:
    """What to call ``metric``: the profile's word for what it is of comes first."""
    asked = pattern.metrics[metric]
    if asked.change is not None and asked.against is not None:
        base = metric_name(pattern, titles, asked.change, lang)
        words = _EARLIER.get(lang, _EARLIER["en"])
        if asked.part == "before":
            return f"{base}, {words[asked.against]}"
        if asked.part == "last":
            return f"{base}, geçen ay" if lang == "tr" else f"{base}, last month"
        return f"{base}, fark" if lang == "tr" else f"{base}, difference"
    own = titles[asked.of].get(lang) if asked.of and asked.of in titles else ""
    name = own or asked.title.get(lang) or asked.of or metric
    if asked.agg in ("count", "count_distinct"):
        return f"{name} sayısı" if lang == "tr" else f"Number of {name}"
    return name


def metric_currency(pattern: Pattern, units: Mapping[str, str], metric: str) -> str:
    """The ISO code of the money ``metric`` is in: a sum of it, or so much of it per
    document. Empty where it is no money, or its unit (``units``, by role) is no such code."""
    asked = pattern.metrics[metric]
    if asked.change is not None:
        return metric_currency(pattern, units, asked.change)
    if asked.ratio is not None:
        top, bottom = (metric_currency(pattern, units, part) for part in asked.ratio)
        return "" if bottom else top
    unit = units.get(asked.of or "", "")
    if asked.agg in ("count", "count_distinct") or not _ISO_CURRENCY.fullmatch(unit):
        return ""
    return unit


def planned(pattern: Pattern, plan: Plan | None, titles: Mapping[str, LocalizedText]) -> Pattern:
    """``pattern`` with the charts and the layout ``plan`` asks for.

    ``titles`` are the profile's names for its roles.

    Raises:
        PatternError: When the plan names a metric or a role the pattern has not.
    """
    if plan is None or not plan.needs:
        return pattern
    for need in plan.needs:
        for metric in need.metrics:
            if metric not in pattern.metrics:
                raise PatternError(f"plan: '{metric}' is no metric of {pattern.name}")
    charts = {need.chart_name: _chart(pattern, need, titles) for need in plan.needs}
    data = pattern.model_dump()
    for need in plan.needs:
        if need.against:
            base = need.metrics[0]
            for part, name in zip(_PARTS, _change_metrics(need), strict=True):
                data["metrics"][name] = {
                    "change": base,
                    "part": part,
                    "against": need.against,
                    "format": pattern.metrics[base].format,
                }
    data["charts"] = {name: chart.model_dump() for name, chart in charts.items()}
    data["layout"] = _layout(plan.needs)
    return Pattern.model_validate(data)


def _change_metrics(need: Need) -> tuple[str, ...]:
    return tuple(f"{need.metrics[0]}_{part}_{need.against}" for part in _PARTS)


def _chart(pattern: Pattern, need: Need, titles: Mapping[str, LocalizedText]) -> Chart:
    drawn: tuple[ChartType, int | None] = {
        "total": ("big_number", None),
        "trend": ("line", None),
        "ranking": ("table", TABLE_LIMIT) if need.as_table else ("bar", BAR_LIMIT),
        "share": ("pie", None),
        "change": ("change", TABLE_LIMIT if need.by else None),
        "detail": ("table", DETAIL_LIMIT),
    }[need.kind]  # type: ignore[assignment]
    return Chart(
        type=drawn[0],
        metrics=_change_metrics(need) if need.against else need.metrics,
        x="date" if need.kind == "trend" else None,
        by=need.by,
        grain=need.grain,
        limit=drawn[1],
        title=LocalizedText(
            texts={lang: _title(pattern, need, titles, lang) for lang in _LANGUAGES}
        ),
    )


def _title(pattern: Pattern, need: Need, titles: Mapping[str, LocalizedText], lang: str) -> str:
    what = metric_name(pattern, titles, need.metrics[0], lang)
    by = (titles[need.by].get(lang) if need.by and need.by in titles else "") or need.by
    english = lang == "en"
    if need.grain:
        grain = _GRAIN_WORDS[lang][need.grain]
        text = f"{what} per {grain}" if english else f"{grain} {what}"
    elif need.against:
        earlier = _EARLIER[lang][need.against]
        if english:
            text = f"{what}{f' by {by}' if by else ''}, last month against {earlier}"
        else:
            text = f"{f'{by} kırılımında ' if by else ''}{what}: geçen ay ve {earlier}"
    elif need.kind == "ranking":
        text = f"{what} by {by}" if english else f"{by} kırılımında {what}"
    elif need.kind == "share":
        text = f"Share of {what} by {by}" if english else f"{what} içinde {by} payları"
    elif need.kind == "detail":
        text = f"Figures by {by}" if english else f"{by} kırılımında rakamlar"
    else:
        text = what
    # A title's braces name roles (pattern.Chart): a column's own are not that.
    return text.replace("{", "(").replace("}", ")")


def _layout(needs: Sequence[Need]) -> tuple[tuple[str, ...], ...]:
    """Totals four to a row, then what they were before, what runs over time, and the
    breakdowns, two to a row."""
    rows: list[tuple[str, ...]] = []
    parts = (
        ([n for n in needs if n.kind == "total"], 4),
        ([n for n in needs if n.kind == "change" and not n.by], 2),
        ([n for n in needs if n.kind == "trend"], 2),
        ([n for n in needs if n.by], 2),
    )
    for held, width in parts:
        names = [need.chart_name for need in held]
        rows += [tuple(names[i : i + width]) for i in range(0, len(names), width)]
    return tuple(rows)
