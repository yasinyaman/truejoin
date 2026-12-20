"""Runs discovery on a database and scores it against the hand-written profile.

    survey -> take the expected fact table's candidate -> draft -> score

The fact table is taken as given when it is among the candidates: choosing
among them is the person's first step, and its rank is scored separately.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Awaitable, Callable
from typing import Any

from bench.discovery.score import Proposal, Score, score
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.application.dashboards.discovery import Survey, survey
from truejoin.application.dashboards.drafting import Draft, draft
from truejoin.application.dashboards.linking import (
    open_columns,
    open_links,
    with_document,
    with_links,
)
from truejoin.domain.dashboards.pattern import Pattern
from truejoin.domain.dashboards.profile import Profile
from truejoin.domain.dashboards.questions import Question, afterwards, answered, follows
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
    links_by: LinksAnswer | None = None,
) -> tuple[Score, Draft]:
    """Survey, draft, have the questions answered by someone who knows, and score.

    With ``answer=False`` the draft is scored as discovery left it. ``links_by``
    answers the questions about what hangs on what in place of the person who
    knows (a model, the list's own ticks); what it answers is not counted as a
    question to a person. It may return None to leave one to the person.
    """
    found = await survey(profiler)
    names = tuple(c.table for c in found.candidates)
    picked = next((c for c in found.candidates if c.table == expected.fact.table), None)
    if picked is None:
        picked = found.candidates[0]
    declares = any(r.declared for p in found.profiles.values() for r in p.references)
    asked = 0

    # What hangs on what, where the database does not say: asked before drafting.
    right = _links_of(expected)
    for question in await open_links(profiler, found, picked):
        said = await links_by(question, found, picked.table) if links_by else None
        if said is None:
            said = [
                index
                for index, choice in enumerate(question.choices)
                if choice.link is not None and (picked.table, *choice.link) in right
            ][:1] or [len(question.choices) - 1]
            said = said if answer else list(question.assumed)
            asked += answer
        picked = with_document(found, picked, question, said)
    for question in await open_columns(profiler, found, picked):
        said = await links_by(question, found, picked.table) if links_by else None
        if said is None:
            said = [
                index
                for index, choice in enumerate(question.choices)
                if choice.link is not None and (choice.of, *choice.link) in right
            ]
            said = said if answer else list(question.assumed)
            asked += answer
        found = with_links(found, question, said)

    compiler = SqlglotDatasetCompiler()
    made = await draft(
        profiler, found, picked, pattern=pattern, dialect=expected.dialect,
        languages=languages, today=today, compiler=compiler, source=database,
    )  # fmt: skip
    profile, open_aspects = made.profile, set(made.unsure)
    if answer and profile.fact.table == expected.fact.table:
        waiting = list(made.questions)
        last: Question | None = None
        while waiting:
            question = waiting.pop(0)
            picked_choices = await _knowing_answer(
                pattern, expected, profile, question, database, names
            )
            asked += 1
            further = follows(question, picked_choices)
            waiting[:0] = further
            last = afterwards(question, picked_choices, last)
            if not further:
                profile = answered(profile, question, picked_choices)
                open_aspects.discard(question.about)
            if not waiting and last is not None:
                waiting, last = [last], None
    proposal = Proposal(
        candidates=names,
        profile=profile,
        unsure=frozenset(open_aspects),  # type: ignore[arg-type]
        questions=asked if answer else 0,
        offered=tuple((b.expr, b.joins, b.same_as) for b in made.breakdowns),
        declares_keys=declares,
    )
    return await score(schema, pattern, expected, proposal, database), made


#: Answers a question about what hangs on what: the indexes picked, or None to
#: leave it to the person who knows. Given the question, the survey so far and
#: the fact table.
LinksAnswer = Callable[[Question, Survey, str], Awaitable[list[int] | None]]


def _links_of(profile: Profile) -> set[tuple[str, str, str, str]]:
    """Every join of ``profile`` as (table, its column, the table joined, that table's key)."""
    tables = {profile.fact.alias: profile.fact.table}
    tables.update({join.alias: join.table for join in profile.joins})
    found = set()
    for join in profile.joins:
        for key, other in join.match.items():
            alias, _, column = other.partition(".")
            found.add((tables.get(alias, alias), column, join.table, key))
    return found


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
    if question.negates is not None:
        # Which values take away from the total: none, one, or two of them, whichever
        # leaves the least wrong.
        tries: list[list[int]] = [[]]
        indexes = range(len(question.choices))
        tries += [[i] for i in indexes]
        tries += [[i, j] for i in indexes for j in indexes if i < j]
        kept, least = [], None
        for picks in tries:
            one = await score(
                "",
                pattern,
                expected,
                Proposal(candidates=names, profile=answered(profile, question, picks)),
                database,
            )
            wrong = (question.about in one.wrong, len(one.wrong), len(one.roles_missed))
            if least is None or wrong < least:
                kept, least = picks, wrong
        return kept
    if question.several:
        # Which columns say whether a row counts: each one that, with the right
        # values of it, takes away rows that do not count and none that do.
        async def rows_of(one: Profile) -> set[str]:
            found = await database.execute_query(compiler.compile(one).sql)
            return {str(row["row_id"]) for row in found}

        right, now = await rows_of(expected), await rows_of(profile)
        said = []
        for index, choice in enumerate(question.choices):
            if choice.then is None:
                continue
            values = await _knowing_answer(pattern, expected, profile, choice.then, database, names)
            narrowed = answered(profile, choice.then, values)
            left = await rows_of(narrowed)
            if now & right <= left and len(left) < len(now):
                # No more than are needed: what an earlier one took away is not asked again.
                said.append(index)
                profile, now = narrowed, left
        return said
    best, fewest = 0, None
    for index, choice in enumerate(question.choices):
        if choice.then is not None:
            # Which column, then which of its values: judged by where both lead.
            tried = answered(
                profile,
                choice.then,
                await _knowing_answer(pattern, expected, profile, choice.then, database, names),
            )
        else:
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
