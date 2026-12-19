"""What hangs on what, where the database does not say: asked, not guessed.

A database that declares its foreign keys needs none of this. One that does
not, and keys its tables by number, leaves discovery with lists: for a column,
the tables whose key holds every one of its values. The data can make such a
list short; it cannot pick from it (run on schemas it had not seen, a rule
that picked by the column's name found nothing). So the lists are put to a
person as questions, before the profile is drafted, and what they answer is
then treated as the database's own word.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence

from truejoin.application.dashboards.discovery import (
    SHORTLIST,
    FactCandidate,
    Link,
    Survey,
    dates_of,
    offers,
    supposed_references,
)
from truejoin.domain.dashboards.questions import Choice, Question
from truejoin.domain.dashboards.table_profile import Reference, TableProfile
from truejoin.ports.table_profiler import TableProfiler

#: How many links one question lists.
LINKS_LISTED = 12


async def open_links(
    profiler: TableProfiler, found: Survey, candidate: FactCandidate
) -> list[Question]:
    """The questions to ask about ``candidate`` before it is drafted; none for a
    table whose database declares what it points at."""
    asked: list[Question] = []
    if candidate.document is None and candidate.possible:
        asked.append(
            Question(
                about="document",
                ask=f"Are the rows of {candidate.table} lines of a document?",
                choices=(
                    *(
                        Choice(
                            label=f"of {link.to_table}, through {link.column}",
                            effect=f"{found.profiles[link.to_table].rows} rows",
                            link=(link.column, link.to_table, link.to_column),
                        )
                        for link in candidate.possible
                    ),
                    Choice(label="no: each row stands by itself"),
                ),
                table=candidate.table,
            )
        )
    return asked


async def open_columns(
    profiler: TableProfiler, found: Survey, candidate: FactCandidate
) -> list[Question]:
    """For the fact table and its document, if they declare nothing: which of
    their number columns point at which table. Asked once the document is known."""
    asked: list[Question] = []
    tables = [candidate.table] + ([candidate.document.to_table] if candidate.document else [])
    housekeeping = frozenset(found.housekeeping)
    for table in tables:
        profile = found.profiles[table]
        if profile.references or table in found.asked:
            continue
        listed: list[Choice] = []
        ticked: list[int] = []
        # What the column's name says, where it says one thing: ticked, to be confirmed.
        by_name = {
            (reference.column, reference.table)
            for reference in await supposed_references(
                profiler, found.profiles, housekeeping, table
            )
        }
        for column, fitting in (
            await offers(profiler, found.profiles, housekeeping, table)
        ).items():
            if candidate.document is not None and (table, column) == (
                candidate.table,
                candidate.document.column,
            ):
                continue
            fitting.sort(key=lambda f: (f[0].column, f[0].table) not in by_name)
            for reference, covered, named in fitting[:SHORTLIST]:
                if len(listed) == LINKS_LISTED:
                    break
                if (reference.column, reference.table) in by_name:
                    ticked.append(len(listed))
                listed.append(
                    Choice(
                        label=f"{column} is a {reference.table}",
                        effect=f"reaches {covered:.0%} of its rows"
                        + (", and is named after its key" if named else ""),
                        link=(reference.column, reference.table, reference.to_column),
                    )
                )
        if listed:
            asked.append(
                Question(
                    about="links",
                    ask=(
                        f"{table} declares no foreign key. Every value of these columns is a key "
                        "of the table beside it, which may be chance. Which are right?"
                    ),
                    choices=tuple(listed),
                    assumed=tuple(ticked),
                    several=True,
                    table=table,
                )
            )
    return asked


def with_document(
    found: Survey, candidate: FactCandidate, question: Question, picked: Sequence[int]
) -> FactCandidate:
    """``candidate`` with the document a person said its rows are lines of."""
    link = question.choices[picked[0]].link if picked else None
    if link is None:
        return dataclasses.replace(candidate, possible=())
    column, table, key = link
    return dataclasses.replace(
        candidate,
        document=Link(candidate.table, column, table, key, "human"),
        document_dates=dates_of(found.profiles[table], frozenset(found.housekeeping)),
        possible=(),
    )


def with_links(found: Survey, question: Question, picked: Sequence[int]) -> Survey:
    """``found`` with the links a person confirmed for ``question``'s table.

    One table per column: of two confirmed for the same column the first
    listed stays. Nothing else is supposed of that table afterwards.
    """
    assert question.table is not None
    profile: TableProfile = found.profiles[question.table]
    references: dict[str, Reference] = {}
    for index in picked:
        link = question.choices[index].link
        if link is not None and link[0] not in references:
            references[link[0]] = Reference(*link, declared=False, confirmed=True)
    profiles = dict(found.profiles)
    profiles[question.table] = dataclasses.replace(
        profile, references=(*profile.references, *references.values())
    )
    return dataclasses.replace(found, profiles=profiles, asked=found.asked | {question.table})
