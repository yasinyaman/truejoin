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
SCORED_KINDS = ("date", "measure", "dimension")
#: A proposal's dataset is read whole to compare it: worlds are small, and a
#: real schema is scored on a sample of this many rows at most.
MAX_ROWS = 20_000


@dataclass(frozen=True)
class Thresholds:
    fact_in_top: int
    join_recall_min: float
    role_accuracy_min: float
    wrong_but_sure_max: int
    questions_max: int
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


@dataclass(frozen=True)
class Score:
    schema: str
    #: 1 is first; None when the expected table is not among the candidates.
    fact_rank: int | None
    joins_found: int
    joins_expected: int
    roles_right: int
    roles_expected: int
    #: Expected roles no proposal role matched.
    roles_missed: tuple[str, ...]
    wrong: frozenset[Aspect]
    wrong_but_sure: frozenset[Aspect]
    questions: int
    approvals: int
    notes: tuple[str, ...] = field(default_factory=tuple)


async def score(
    schema: str, pattern: Pattern, expected: Profile, proposal: Proposal, database: SqlReader
) -> Score:
    """Compare ``proposal`` with ``expected`` on the rows ``database`` holds."""
    got = proposal.profile
    rank = (
        proposal.candidates.index(expected.fact.table) + 1
        if expected.fact.table in proposal.candidates
        else None
    )
    want_joins, have_joins = _joins(expected), _joins(got)
    scored = [name for name in expected.roles if pattern.roles[name].kind in SCORED_KINDS]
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
        if one.questions > limits.questions_max:
            failed.append(
                f"{one.schema}: {one.questions} questions (at most {limits.questions_max})"
            )
        if one.approvals < limits.approvals_min:
            failed.append(f"{one.schema}: published with no approval")
    joins = _share(sum(s.joins_found for s in scores), sum(s.joins_expected for s in scores))
    if joins < limits.join_recall_min:
        failed.append(f"joins: {joins:.0%} found (at least {limits.join_recall_min:.0%})")
    roles = _share(sum(s.roles_right for s in scores), sum(s.roles_expected for s in scores))
    if roles < limits.role_accuracy_min:
        failed.append(f"roles: {roles:.0%} right (at least {limits.role_accuracy_min:.0%})")
    return failed


def report(scores: Iterable[Score]) -> str:
    """The scores as a table to read, one line per schema."""
    lines = ["schema       fact  joins  roles  wrong        unflagged    questions"]
    for one in scores:
        lines.append(
            f"{one.schema:<12} {one.fact_rank or '-':<5} "
            f"{one.joins_found}/{one.joins_expected:<4} {one.roles_right}/{one.roles_expected:<4} "
            f"{','.join(sorted(one.wrong)) or '-':<12} "
            f"{','.join(sorted(one.wrong_but_sure)) or '-':<12} {one.questions}"
        )
    return "\n".join(lines)


# -- inside ----------------------------------------------------------------------


def _share(part: int, whole: int) -> float:
    return 1.0 if whole == 0 else part / whole


def _joins(profile: Profile) -> frozenset[frozenset[tuple[str, str]]]:
    """Each join as the two columns it equates, by table: aliases do not matter."""
    tables = {profile.fact.alias: profile.fact.table}
    tables.update({join.alias: join.table for join in profile.joins})
    found = set()
    for join in profile.joins:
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
