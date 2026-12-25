"""The menu: every question the settled rows, amounts and date can answer (ADR 19).

One line is one question a dashboard may answer. Lines the data does not bear
out are left off, and the question says why. What is picked becomes the
profile's breakdowns and its plan; picking what comes ticked gives the
pattern's own dashboard.
"""

from __future__ import annotations

import asyncio
import datetime as dt
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial
from itertools import batched
from typing import Any

from truejoin.application.dashboards.drafting import (
    DIMENSIONS,
    FEW_VALUES,
    Breakdown,
    with_breakdowns,
)
from truejoin.domain.dashboards.identity import output_column
from truejoin.domain.dashboards.months import MONTHS_BACK
from truejoin.domain.dashboards.pattern import Against, Grain, Pattern
from truejoin.domain.dashboards.plan import MAX_CHARTS, Need, Plan, metric_name
from truejoin.domain.dashboards.profile import Profile
from truejoin.domain.dashboards.questions import Choice, Question
from truejoin.ports.database import SqlReader
from truejoin.ports.dataset_sql import DatasetSqlCompiler

#: A pie of more slices than this is not read. A share of more values would need a
#: bar in percent, which has not been tried on Superset.
MAX_SHARES = 6
#: Fewer periods than this is no course over time.
MIN_PERIODS = 3
#: How near a month's end (or its first day) the rows must reach for it to be whole: a
#: shop shut on the last Sunday has none, a load that is weeks behind has half a month.
SLACK_DAYS = 7
GRAINS: tuple[Grain, ...] = ("week", "month", "quarter", "year")
EXTENT_TIMEOUT_SECONDS = 30.0


@dataclass(frozen=True, slots=True)
class Line:
    #: ``need.by`` is empty until it is picked: ``breakdown`` says which it is.
    #: A ``filter`` draws nothing: the dashboard can be narrowed by its breakdown.
    kind: str
    metrics: tuple[str, ...]
    grain: Grain | None = None
    breakdown: Breakdown | None = None
    against: Against | None = None

    @property
    def key(self) -> tuple[str, tuple[str, ...], str | None, str | None, str | None]:
        by = self.breakdown.expr if self.breakdown else None
        return (self.kind, self.metrics, self.grain, by, self.against)


@dataclass(frozen=True, slots=True)
class Menu:
    question: Question
    lines: tuple[Line, ...]

    def problem(self, picked: Sequence[int]) -> str | None:
        """Why ``picked`` makes no dashboard, or None when it does."""
        lines = [self.lines[i] for i in picked]
        charts = sum(line.kind != "filter" for line in lines)
        if not charts:
            return "Pick at least one."
        if charts > MAX_CHARTS:
            return f"At most {MAX_CHARTS} charts."
        if len(_breakdowns(lines)) > DIMENSIONS:
            return f"At most {DIMENSIONS} breakdowns."
        return None

    def applied(self, pattern: Pattern, profile: Profile, picked: Sequence[int]) -> Profile:
        """``profile`` with the breakdowns ``picked`` reads, and the plan it makes."""
        if set(picked) == set(self.question.assumed):
            return profile
        lines = [self.lines[i] for i in picked]
        used = _breakdowns(lines)
        # Every breakdown a chart reads is a filter already: its own line adds nothing.
        drawn = {line.breakdown.expr for line in lines if line.breakdown and line.kind != "filter"}
        lines = [
            line
            for line in lines
            if line.kind != "filter" or (line.breakdown and line.breakdown.expr not in drawn)
        ]
        now = [r.expr for n, r in profile.roles.items() if n.startswith("dimension_")]
        if sorted(b.expr for b in used) != sorted(now):
            profile = with_breakdowns(profile, used)
        # The pattern may draw what is not offered here (weeks, over two of them):
        # leaving every offered line of its own ticked still asks for no plan.
        own = {line.key for line in _own(pattern, profile, used)}
        if {line.key for line in lines} == own & {line.key for line in self.lines}:
            return profile
        roles = {r.expr: n for n, r in profile.roles.items() if n.startswith("dimension_")}
        needs = tuple(
            Need.model_validate(
                {
                    "kind": line.kind,
                    "metrics": line.metrics,
                    "grain": line.grain,
                    "against": line.against,
                    "by": roles[line.breakdown.expr] if line.breakdown else None,
                    "as_table": line.kind == "ranking"
                    and line.breakdown is not None
                    and line.breakdown.values > FEW_VALUES,
                }
            )
            for line in lines
            if line.kind != "filter"
        )
        return profile.model_copy(update={"plan": Plan(needs=needs)})


def _breakdowns(lines: Iterable[Line]) -> list[Breakdown]:
    return list({line.breakdown.expr: line.breakdown for line in lines if line.breakdown}.values())


def _drawable(pattern: Pattern, profile: Profile) -> tuple[str, ...]:
    return tuple(m for m in pattern.metrics if pattern.roles_of_metric(m) <= set(profile.roles))


def _own(pattern: Pattern, profile: Profile, breakdowns: Sequence[Breakdown]) -> list[Line]:
    """What the pattern draws by itself over ``breakdowns``."""
    return [
        *(Line("total", (metric,)) for metric in _drawable(pattern, profile)),
        Line("trend", ("total_1",), "week"),
        *(Line("ranking", ("total_1",), breakdown=b) for b in breakdowns),
    ]


async def menu_for(
    compiler: DatasetSqlCompiler,
    source: SqlReader,
    pattern: Pattern,
    profile: Profile,
    offered: Sequence[Breakdown],
) -> Menu:
    """The menu of ``profile``, with ``offered`` to break its amounts down by."""
    titles = {name: role.title for name, role in profile.roles.items()}
    metrics = _drawable(pattern, profile)
    sums = tuple(m for m in metrics if pattern.metrics[m].agg == "sum")
    asked = tuple(m for m in metrics if m != "rows")  # a count of rows is a total, no more
    said = {m: metric_name(pattern, titles, m, "en") for m in metrics}
    notes: list[str] = []
    lines: list[Line] = []
    choices: list[Choice] = []

    def add(line: Line, label: str, group: str) -> None:
        lines.append(line)
        by = line.breakdown.expr if line.breakdown else None
        choices.append(Choice(label=label, group=group, of=by, chart=line.kind != "filter"))

    for metric in metrics:
        add(Line("total", (metric,)), f"{said[metric]}, in total", "Totals")

    offered = await _counted(compiler, source, profile, offered)
    row = await _extent(compiler, source, profile)
    span = _days(row) if row is not None else None
    grains = [g for g in GRAINS if span and _periods(*span, g) >= MIN_PERIODS]
    if span is None:
        notes.append("Nothing over time is offered: the dates could not be read.")
    elif len(grains) < len(GRAINS):
        without = ", ".join(g for g in GRAINS if g not in grains)
        notes.append(
            f"The rows run from {span[0]} to {span[1]}: fewer than {MIN_PERIODS} periods "
            f"by {without}, so that is not offered."
        )
    for metric in asked:
        for grain in grains:
            add(Line("trend", (metric,), grain), f"{said[metric]} per {grain}", "Over time")
    against = _compared(span) if span is not None else None
    earlier = "the same month a year before" if against == "year" else "the month before"
    if against is not None:
        for metric in asked:
            add(
                Line("change", (metric,), against=against),
                f"{said[metric]}, last month against {earlier}",
                "Over time",
            )
    elif span is not None:
        notes.append(
            "No month is compared with an earlier one: the rows do not hold the whole of last "
            "month and the month before it."
        )

    single = [b for b in offered if b.values < 2]
    many = [b for b in offered if b.values > MAX_SHARES]
    for b in offered:
        if b.values < 2:
            continue
        group = f"By {b.title}: {b.expr} ({b.values} values)"
        for metric in asked:
            add(Line("ranking", (metric,), breakdown=b), f"{said[metric]} by {b.title}", group)
        if against is not None:
            for metric in asked:
                if pattern.metrics[metric].ratio is None:
                    add(
                        Line("change", (metric,), breakdown=b, against=against),
                        f"{said[metric]} by {b.title}, last month against {earlier}",
                        group,
                    )
        if b.values <= MAX_SHARES:
            for metric in sums:
                add(
                    Line("share", (metric,), breakdown=b),
                    f"Share of {said[metric]} by {b.title}",
                    group,
                )
        if len(asked) > 1:
            add(Line("detail", asked, breakdown=b), f"All figures side by side by {b.title}", group)
        add(Line("filter", (), breakdown=b), f"Filter by {b.title} (no chart)", group)
    if single:
        notes.append(
            f"Not offered, one value at most among the rows that count: {', '.join(b.title for b in single)}."
        )
    if many:
        notes.append(
            f"Shares are offered for up to {MAX_SHARES} values: not for "
            f"{', '.join(b.title for b in many)}."
        )

    current = {r.expr for n, r in profile.roles.items() if n.startswith("dimension_")}
    own = {line.key for line in _own(pattern, profile, [b for b in offered if b.expr in current])}
    question = Question(
        about="menu",
        ask=(
            "What should the dashboard answer "
            f"(at most {MAX_CHARTS} charts and {DIMENSIONS} breakdowns)?"
        ),
        choices=tuple(choices),
        assumed=tuple(i for i, line in enumerate(lines) if line.key in own),
        several=True,
        notes=tuple(notes),
    )
    return Menu(question, tuple(lines))


async def _counted(
    compiler: DatasetSqlCompiler,
    source: SqlReader,
    profile: Profile,
    offered: Sequence[Breakdown],
) -> list[Breakdown]:
    """``offered`` with how many values each has among the rows that count: a state has
    one once only confirmed orders do. As it was where that cannot be read."""
    counts: dict[str, int] = {}
    for some in batched(offered, DIMENSIONS):
        try:
            tried = with_breakdowns(profile, some)
        except ValueError:  # two of them name two tables alike
            continue
        roles = {n: r.expr for n, r in tried.roles.items() if n.startswith("dimension_")}
        row = await _extent(compiler, source, tried, tuple(roles))
        if row is not None:
            counts |= {expr: int(row[f"n_{role}"] or 0) for role, expr in roles.items()}
    return [replace(b, values=counts.get(b.expr, b.values)) for b in offered]


async def borne_out(
    compiler: DatasetSqlCompiler, source: SqlReader, profile: Profile
) -> tuple[Profile, tuple[str, ...]]:
    """``profile`` on another database: its plan without what that one's rows do not
    bear out, and what was dropped. Unchanged where the rows cannot be read."""
    plan = profile.plan
    if plan is None or not plan.needs:
        return profile, ()
    roles = sorted({need.by for need in plan.needs if need.by})
    row = await _extent(compiler, source, profile, roles)
    if row is None:
        return profile, ()
    span = _days(row)

    def holds(need: Need) -> bool:
        if need.grain:
            return span is not None and _periods(*span, need.grain) >= MIN_PERIODS
        if need.against and not (span is not None and _reaches(span, need.against)):
            return False
        values = int(row[f"n_{need.by}"] or 0) if need.by else 2
        return values >= 2 and (need.kind != "share" or values <= MAX_SHARES)

    kept = tuple(need for need in plan.needs if holds(need))
    dropped = tuple(need.chart_name for need in plan.needs if need not in kept)
    plan = Plan(name=plan.name, needs=kept)
    return profile.model_copy(update={"plan": plan if kept or plan.name else None}), dropped


async def _extent(
    compiler: DatasetSqlCompiler, source: SqlReader, profile: Profile, roles: Sequence[str] = ()
) -> dict[str, Any] | None:
    """The first and last date of the rows that count and how many values each role has;
    None when that cannot be read."""
    quote = partial(output_column, profile.dialect)
    asked = [f"MIN({quote('date')}) AS first_day", f"MAX({quote('date')}) AS last_day"]
    asked += [f"COUNT(DISTINCT {quote(role)}) AS n_{role}" for role in roles]
    try:
        sql = f"SELECT {', '.join(asked)} FROM ({compiler.compile(profile).sql}) q"
        rows = await asyncio.wait_for(source.execute_query(sql), EXTENT_TIMEOUT_SECONDS)
    except Exception:  # the source refused: what is offered goes without
        return None
    return {str(key).lower(): value for key, value in rows[0].items()}


def _days(row: Mapping[str, Any]) -> tuple[dt.date, dt.date] | None:
    """A date, a timestamp or its text: all begin with the day."""
    try:
        first, last = (dt.date.fromisoformat(str(row[k])[:10]) for k in ("first_day", "last_day"))
    except ValueError:  # no row has a date
        return None
    return first, last


def _today() -> dt.date:
    return dt.date.today()


def _reaches(span: tuple[dt.date, dt.date], against: Against) -> bool:
    """Whether the rows hold the whole of last month and of the month it is held against."""
    slack = dt.timedelta(days=SLACK_DAYS)
    this = _today().replace(day=1)
    months = this.year * 12 + this.month - 1 - MONTHS_BACK[against]
    earlier = dt.date(months // 12, months % 12 + 1, 1)
    return span[0] <= earlier + slack and span[1] >= this - slack


def _compared(span: tuple[dt.date, dt.date]) -> Against | None:
    """The month last month is held against: a year before where the rows reach it."""
    return next((a for a in ("year", "month") if _reaches(span, a)), None)


def _periods(first: dt.date, last: dt.date, grain: Grain) -> int:
    """How many calendar periods ``first`` to ``last`` touches."""
    if grain == "week":
        monday = [day - dt.timedelta(days=day.weekday()) for day in (first, last)]
        return (monday[1] - monday[0]).days // 7 + 1
    months = {"month": 1, "quarter": 3, "year": 12}[grain]
    began, ended = ((day.year * 12 + day.month - 1) // months for day in (first, last))
    return ended - began + 1
