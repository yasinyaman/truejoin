"""Scores a discovered profile against the one written by hand.

Two profiles are compared by what they read, never by their text: both are
run on the world and their rows put side by side. A role is right when some
role of the same kind in the proposal has the same value on every row; a
measure divided the other way round, or a date taken from another column, is
then wrong however reasonable its expression looks.

What discovery hands over is a ``Proposal``: its ranked fact tables, the
profile it would publish, what it says it is unsure of, and how many
questions it asked. "Wrong but sure" is the failure that matters most: an
aspect that is wrong and that discovery did not flag.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

import yaml

from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.domain.dashboards.pattern import Pattern
from truejoin.domain.dashboards.profile import Profile
from truejoin.ports.database import SqlReader

Aspect = Literal["fact", "rows", "measure", "date"]
SCORED_KINDS = ("date", "measure")
#: A proposal's dataset is read whole to compare it: worlds are small, and a
#: real schema is scored on a sample of this many rows at most.
MAX_ROWS = 20_000


@dataclass(frozen=True)
class Thresholds:
    fact_in_top: int
    join_recall_min: float
    role_accuracy_min: float
    breakdown_offered_within: int
    breakdown_offered_min: float
    wrong_but_sure_max: int
    questions_max: int
    questions_max_undeclared: int
    approvals_min: int

    @classmethod
    def written(cls) -> Thresholds:
        """The thresholds as committed beside this module."""
        text = (Path(__file__).parent / "thresholds.yaml").read_text(encoding="utf-8")
        return cls(**yaml.safe_load(text))


@dataclass(frozen=True)
class Proposal:
    """What discovery hands over for one schema."""

    #: Fact tables, most likely first.
    candidates: tuple[str, ...]
    profile: Profile
    #: What discovery itself says it could not settle.
    unsure: frozenset[Aspect] = frozenset()
    questions: int = 0
    approvals: int = 1
    #: Breakdowns discovery found, best first: each an expression and the joins
    #: it needs, then the expression of the breakdown it puts the same rows
    #: together as (a code beside its name), which it is listed under and
    #: shares a place with. None for one listed by itself.
    offered: tuple[tuple[str, tuple[dict[str, Any], ...], str | None], ...] = ()
    #: Whether the database declares any foreign key at all.
    declares_keys: bool = True


@dataclass(frozen=True)
class Score:
    schema: str
    #: 1 is first; None when the expected table is not among the candidates.
    fact_rank: int | None
    joins_found: int
    joins_expected: int
    roles_right: int
    roles_expected: int
    #: Expected date and measure roles no proposal role matched.
    roles_missed: tuple[str, ...]
    wrong: frozenset[Aspect]
    wrong_but_sure: frozenset[Aspect]
    questions: int
    approvals: int
    notes: tuple[str, ...] = field(default_factory=tuple)
    #: Expected breakdowns in the profile itself, and those among the first
    #: ``breakdown_offered_within`` offered (the profile's own come first).
    breakdowns_chosen: int = 0
    breakdowns_offered: int = 0
    breakdowns_expected: int = 0
    breakdowns_missed: tuple[str, ...] = field(default_factory=tuple)
    declares_keys: bool = True


async def score(
    schema: str,
    pattern: Pattern,
    expected: Profile,
    proposal: Proposal,
    database: SqlReader,
    thresholds: Thresholds | None = None,
) -> Score:
    """Compare ``proposal`` with ``expected`` on the rows ``database`` holds."""
    within = (thresholds or Thresholds.written()).breakdown_offered_within
    got = proposal.profile
    rank = (
        proposal.candidates.index(expected.fact.table) + 1
        if expected.fact.table in proposal.candidates
        else None
    )
    want_joins, have_joins = _joins(expected, _needed(pattern, expected)), _joins(got)
    scored = [name for name in expected.roles if pattern.roles[name].kind in SCORED_KINDS]
    breakdowns = [name for name in expected.roles if pattern.roles[name].kind == "dimension"]
    chosen: list[str] = []
    among: list[str] = []
    wrong: set[Aspect] = set()
    notes: list[str] = []
    right: list[str] = []

    if got.fact.table != expected.fact.table:
        # Another table's rows are not comparable row by row: nothing else can be right.
        wrong.update(("fact", "rows", "measure", "date"))
        notes.append(f"fact is {got.fact.table}, expected {expected.fact.table}")
    else:
        compiler = SqlglotDatasetCompiler()
        want_rows = await _rows(database, compiler.compile(expected).sql)
        have_rows = await _rows(database, compiler.compile(got).sql)
        if set(want_rows) != set(have_rows):
            wrong.add("rows")
            notes.append(
                f"rows: {len(set(have_rows) - set(want_rows))} too many, "
                f"{len(set(want_rows) - set(have_rows))} missing"
            )
        shared = sorted(set(want_rows) & set(have_rows))
        for name in scored:
            kind = pattern.roles[name].kind
            same_kind = [
                n for n in got.roles if n in pattern.roles and pattern.roles[n].kind == kind
            ]
            if shared and any(
                all(_same(kind, want_rows[i][name], have_rows[i][other]) for i in shared)
                for other in same_kind
            ):
                right.append(name)
        mine = [n for n in got.roles if n in pattern.roles and pattern.roles[n].kind == "dimension"]
        for name in breakdowns:
            if shared and any(
                all(_same("dimension", want_rows[i][name], have_rows[i][other]) for i in shared)
                for other in mine
            ):
                chosen.append(name)
        among = list(chosen)
        placed = [got.roles[n].expr for n in mine]
        for expr, _, under in proposal.offered:
            if under is None and expr not in placed and len(placed) < within:
                placed.append(expr)
        more = [
            (expr, joins)
            for expr, joins, under in proposal.offered
            if expr not in placed[: len(mine)] and (under or expr) in placed
        ]
        slots = [n for n in pattern.roles if pattern.roles[n].kind == "dimension"]
        for start in range(0, len(more), max(len(slots), 1)):
            if len(among) == len(breakdowns) or not shared:
                break
            part = more[start : start + len(slots)]
            try:
                tried_rows = await _rows(database, compiler.compile(_showing(got, slots, part)).sql)
            except Exception as error:  # an offer that cannot be read is not an offer
                notes.append(f"offered breakdowns could not be read: {error}"[:200])
                continue
            for name in breakdowns:
                if name not in among and any(
                    all(
                        i in tried_rows
                        and _same("dimension", want_rows[i][name], tried_rows[i][slot])
                        for i in shared
                    )
                    for slot in slots[: len(part)]
                ):
                    among.append(name)
        # The headline and the date must be right in their own place, not just somewhere.
        for aspect, role in (("measure", "measure_1"), ("date", "date")):
            if role in expected.roles and not (
                shared
                and role in got.roles
                and all(
                    _same(pattern.roles[role].kind, want_rows[i][role], have_rows[i][role])
                    for i in shared
                )
            ):
                wrong.add(aspect)  # type: ignore[arg-type]

    return Score(
        schema=schema,
        fact_rank=rank,
        joins_found=len(want_joins & have_joins),
        joins_expected=len(want_joins),
        roles_right=len(right),
        roles_expected=len(scored),
        roles_missed=tuple(name for name in scored if name not in right),
        wrong=frozenset(wrong),
        wrong_but_sure=frozenset(wrong) - proposal.unsure,
        questions=proposal.questions,
        approvals=proposal.approvals,
        notes=tuple(notes),
        breakdowns_chosen=len(chosen),
        breakdowns_offered=len(among),
        breakdowns_expected=len(breakdowns),
        breakdowns_missed=tuple(name for name in breakdowns if name not in among),
        declares_keys=proposal.declares_keys,
    )


def verdict(scores: Iterable[Score], thresholds: Thresholds | None = None) -> list[str]:
    """Every threshold that is not met, in words; empty when all are."""
    limits = thresholds or Thresholds.written()
    scores = list(scores)
    failed = []
    for one in scores:
        if one.fact_rank is None or one.fact_rank > limits.fact_in_top:
            where = "not a candidate" if one.fact_rank is None else f"candidate {one.fact_rank}"
            failed.append(f"{one.schema}: the fact table is {where} (first {limits.fact_in_top})")
        if len(one.wrong_but_sure) > limits.wrong_but_sure_max:
            failed.append(
                f"{one.schema}: wrong and not flagged: {', '.join(sorted(one.wrong_but_sure))}"
            )
        most = limits.questions_max if one.declares_keys else limits.questions_max_undeclared
        if one.questions > most:
            failed.append(f"{one.schema}: {one.questions} questions (at most {most})")
        if one.approvals < limits.approvals_min:
            failed.append(f"{one.schema}: published with no approval")
    joins = _share(sum(s.joins_found for s in scores), sum(s.joins_expected for s in scores))
    if joins < limits.join_recall_min:
        failed.append(f"joins: {joins:.0%} found (at least {limits.join_recall_min:.0%})")
    roles = _share(sum(s.roles_right for s in scores), sum(s.roles_expected for s in scores))
    if roles < limits.role_accuracy_min:
        failed.append(f"roles: {roles:.0%} right (at least {limits.role_accuracy_min:.0%})")
    offered = _share(
        sum(s.breakdowns_offered for s in scores), sum(s.breakdowns_expected for s in scores)
    )
    if offered < limits.breakdown_offered_min:
        failed.append(
            f"breakdowns: {offered:.0%} among the first {limits.breakdown_offered_within} "
            f"offered (at least {limits.breakdown_offered_min:.0%})"
        )
    return failed


def report(scores: Iterable[Score]) -> str:
    """The scores as a table to read, one line per schema."""
    lines = [
        "schema       fact  joins  roles  breakdowns (chosen)  wrong        unflagged    questions"
    ]
    for one in scores:
        lines.append(
            f"{one.schema:<12} {one.fact_rank or '-':<5} "
            f"{one.joins_found}/{one.joins_expected:<4} {one.roles_right}/{one.roles_expected:<4} "
            f"{one.breakdowns_offered}/{one.breakdowns_expected} "
            f"({one.breakdowns_chosen}){'':<13}"
            f"{','.join(sorted(one.wrong)) or '-':<12} "
            f"{','.join(sorted(one.wrong_but_sure)) or '-':<12} {one.questions}"
        )
    return "\n".join(lines)


# -- inside ----------------------------------------------------------------------


def _share(part: int, whole: int) -> float:
    return 1.0 if whole == 0 else part / whole


def _needed(pattern: Pattern, profile: Profile) -> frozenset[str]:
    """Aliases of the joins that something other than a breakdown reads: the
    date, a measure, a key, a filter, the header, and the joins those go through."""
    texts = [
        role.expr for name, role in profile.roles.items() if pattern.roles[name].kind != "dimension"
    ]
    texts += [role.unit for role in profile.roles.values() if role.unit]
    texts += [f.expr for f in profile.filters]
    if profile.header is not None:
        texts += [f"{profile.header.alias}."]
    by_alias = {join.alias: join for join in profile.joins}
    needed: set[str] = set()
    while texts:
        text = texts.pop()
        for alias, join in by_alias.items():
            if alias not in needed and re.search(rf"(?<![\w.]){re.escape(alias)}\.", text):
                needed.add(alias)
                texts += list(join.match.values())
    # An inner join decides which rows there are, whoever reads it.
    needed |= {join.alias for join in profile.joins if join.type == "inner"}
    return frozenset(needed)


def _showing(
    profile: Profile, slots: list[str], part: list[tuple[str, tuple[dict[str, Any], ...]]]
) -> Profile:
    """``profile`` with its breakdowns replaced by the offered ones in ``part``."""
    data = profile.model_dump(mode="json", exclude_none=True)
    data.pop("certification", None)
    for slot in slots:
        data["roles"].pop(slot, None)
    have = {join["alias"] for join in data.get("joins", [])}
    for slot, (expr, joins) in zip(slots, part, strict=False):
        data["roles"][slot] = {"expr": expr}
        for join in joins:
            if join["alias"] not in have:
                have.add(join["alias"])
                data.setdefault("joins", []).append(dict(join))
    return Profile.model_validate(data)


def _joins(
    profile: Profile, only: frozenset[str] | None = None
) -> frozenset[frozenset[tuple[str, str]]]:
    """Each join as the two columns it equates, by table: aliases do not matter."""
    tables = {profile.fact.alias: profile.fact.table}
    tables.update({join.alias: join.table for join in profile.joins})
    found = set()
    for join in profile.joins:
        if only is not None and join.alias not in only:
            continue
        for column, other in join.match.items():
            alias, _, far = other.partition(".")
            found.add(
                frozenset(
                    {
                        (join.table.lower(), column.lower()),
                        (tables.get(alias, alias).lower(), far.lower()),
                    }
                )
            )
    return frozenset(found)


async def _rows(database: SqlReader, sql: str) -> dict[str, Mapping[str, Any]]:
    rows = await database.execute_query(sql)
    assert len(rows) <= MAX_ROWS, "score a real schema on a sample, not on every row"
    return {str(row["row_id"]): row for row in rows}


def _same(kind: str, want: Any, have: Any) -> bool:
    if want is None or have is None:
        return want is None and have is None
    if kind == "measure":
        try:
            a, b = Decimal(str(want)), Decimal(str(have))
        except InvalidOperation:
            return False
        return abs(a - b) <= max(Decimal("0.01"), abs(a) * Decimal("0.0005"))
    if kind == "date":
        return _day(want) == _day(have)
    return str(want) == str(have)


def _day(value: Any) -> Any:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value[:10])
        except ValueError:
            return value
    return value
