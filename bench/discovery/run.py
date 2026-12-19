"""Runs discovery on a database and scores it against the hand-written profile.

    survey -> take the expected fact table's candidate -> draft -> score

The fact table is taken as given when it is among the candidates: choosing
among them is the person's first step, and its rank is scored separately.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from bench.discovery.score import Proposal, Score, score
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.application.dashboards.discovery import survey
from truejoin.application.dashboards.drafting import Draft, draft
from truejoin.domain.dashboards.pattern import Pattern
from truejoin.domain.dashboards.profile import Profile
from truejoin.ports.table_profiler import TableProfiler


async def discover_and_score(
    schema: str,
    pattern: Pattern,
    expected: Profile,
    profiler: TableProfiler,
    database: Any,
    *,
    languages: tuple[str, ...] = ("tr", "en"),
    today: dt.date | None = None,
) -> tuple[Score, Draft | None]:
    found = await survey(profiler)
    names = tuple(c.table for c in found.candidates)
    picked = next((c for c in found.candidates if c.table == expected.fact.table), None)
    if picked is None:
        picked = found.candidates[0]
    made = await draft(
        profiler, found, picked, pattern=pattern, dialect=expected.dialect,
        languages=languages, today=today,
        compiler=SqlglotDatasetCompiler(), source=database,
    )  # fmt: skip
    proposal = Proposal(
        candidates=names,
        profile=made.profile,
        unsure=frozenset(made.unsure),  # type: ignore[arg-type]
        questions=len(made.unsure),
    )
    return await score(schema, pattern, expected, proposal, database), made
