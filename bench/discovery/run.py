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
from truejoin.domain.dashboards.questions import Question, answered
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
    answer: bool = True,
) -> tuple[Score, Draft]:
    """Survey, draft, have the questions answered by someone who knows, and score.

    With ``answer=False`` the draft is scored as discovery left it.
    """
    found = await survey(profiler)
    names = tuple(c.table for c in found.candidates)
    picked = next((c for c in found.candidates if c.table == expected.fact.table), None)
    if picked is None:
        picked = found.candidates[0]
    compiler = SqlglotDatasetCompiler()
    made = await draft(
        profiler, found, picked, pattern=pattern, dialect=expected.dialect,
        languages=languages, today=today, compiler=compiler, source=database,
    )  # fmt: skip
    profile, asked, open_aspects = made.profile, 0, set(made.unsure)
    if answer and profile.fact.table == expected.fact.table:
        for question in made.questions:
            picked_choices = await _knowing_answer(
                pattern, expected, profile, question, database, names
            )
            profile = answered(profile, question, picked_choices)
            asked += 1
            open_aspects.discard(question.about)
    proposal = Proposal(
        candidates=names,
        profile=profile,
        unsure=frozenset(open_aspects),  # type: ignore[arg-type]
        questions=asked if answer else 0,
        offered=tuple((b.expr, b.joins, b.same_as) for b in made.breakdowns),
    )
    return await score(schema, pattern, expected, proposal, database), made


async def _knowing_answer(
    pattern: Pattern,
    expected: Profile,
    profile: Profile,
    question: Question,
    database: Any,
    names: tuple[str, ...],
) -> list[int]:
    """What someone who knows the right profile would pick.

    For a question about values: every value some row of the right profile
    has. For the others: the choice that leaves the fewest things wrong.
    """
    compiler = SqlglotDatasetCompiler()
    if question.values_of is not None:
        right = {
            str(row["row_id"])
            for row in await database.execute_query(compiler.compile(expected).sql)
        }
        keep = []
        for index in range(len(question.choices)):
            tried = answered(profile, question, [index])
            rows = {
                str(r["row_id"]) for r in await database.execute_query(compiler.compile(tried).sql)
            }
            if rows and len(rows & right) * 2 >= len(rows):
                keep.append(index)
        return keep or list(question.assumed)
    best, fewest = 0, None
    for index in range(len(question.choices)):
        tried = answered(profile, question, [index])
        one = await score("", pattern, expected, Proposal(names, tried), database)
        wrong = (
            question.about in one.wrong,
            len(one.wrong),
            len(one.roles_missed) + len(one.breakdowns_missed),
        )
        if fewest is None or wrong < fewest:
            best, fewest = index, wrong
    return [best]
