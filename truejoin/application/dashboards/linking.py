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
from truejoin.domain.catalog.join_graph import JoinEdge
from truejoin.domain.dashboards.questions import Choice, Question
from truejoin.domain.dashboards.table_profile import Reference, TableProfile
from truejoin.ports.table_profiler import TableProfileError, TableProfiler

#: How many links are listed for one table.
LINKS_LISTED = 9
#: How many columns are listed for a table one step beyond them.
LINKS_BEYOND = 3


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
    """For the fact table and its document, where they declare nothing: which of
    their number columns point at which table. One question for both, asked
    once the document is known."""
    tables = [candidate.table] + ([candidate.document.to_table] if candidate.document else [])
    housekeeping = frozenset(found.housekeeping)
    listed: list[Choice] = []
    ticked: list[int] = []
    silent: list[str] = []
    for table in tables:
        profile = found.profiles[table]
        if profile.declares_keys or table in found.asked:
            continue
        linked = {reference.column for reference in profile.references}  # by the catalog
        silent.append(table)
        mine = 0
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
            if column in linked:
                continue
            if candidate.document is not None and (table, column) == (
                candidate.table,
                candidate.document.column,
            ):
                continue
            fitting.sort(key=lambda f: (f[0].column, f[0].table) not in by_name)
            for reference, covered, named in fitting[:SHORTLIST]:
                if mine == LINKS_LISTED:
                    break
                mine += 1
                if (reference.column, reference.table) in by_name:
                    ticked.append(len(listed))
                listed.append(
                    Choice(
                        label=f"{column} of {table} is a {reference.table}",
                        effect=f"reaches {covered:.0%} of its rows"
                        + (", and is named after its key" if named else ""),
                        link=(reference.column, reference.table, reference.to_column),
                        of=table,
                    )
                )
    # One step on: what the tables those columns most likely point at point at
    # themselves (a customer's country), the likeliest table for each column only.
    # Confirming one of these does nothing unless the link that leads there is
    # confirmed too.
    beyond = [choice.link[1] for choice in listed if choice.link]
    beyond += [r.table for name in silent for r in found.profiles[name].references]
    for table in dict.fromkeys(beyond):
        profile = found.profiles[table]
        if profile.declares_keys or table in found.asked or table in tables:
            continue
        linked = {reference.column for reference in profile.references}
        by_name = {
            (reference.column, reference.table)
            for reference in await supposed_references(
                profiler, found.profiles, housekeeping, table
            )
        }
        mine = 0
        for column, fitting in (
            await offers(profiler, found.profiles, housekeeping, table)
        ).items():
            if mine == LINKS_BEYOND:
                break
            if column in linked:
                continue
            fitting.sort(key=lambda f: (f[0].column, f[0].table) not in by_name)
            reference, covered, named = fitting[0]
            if reference.table in tables:
                continue  # back to where it came from
            mine += 1
            if (reference.column, reference.table) in by_name:
                ticked.append(len(listed))
            listed.append(
                Choice(
                    label=f"{column} of {table} is a {reference.table}",
                    effect=f"reaches {covered:.0%} of its rows"
                    + (", and is named after its key" if named else ""),
                    link=(reference.column, reference.table, reference.to_column),
                    of=table,
                )
            )
    if not listed:
        return []
    return [
        Question(
            about="links",
            ask=(
                f"{' and '.join(silent)} declare{'s' if len(silent) == 1 else ''} no foreign "
                "key. Every value of these columns is a key of the table beside it, which may "
                "be chance. Which are right?"
            ),
            choices=tuple(listed),
            assumed=tuple(ticked),
            several=True,
        )
    ]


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
    """``found`` with the links a person confirmed for the tables ``question`` is about.

    One table per column: of two confirmed for the same column the first
    listed stays. Nothing else is supposed of those tables afterwards.
    """
    confirmed: dict[str, dict[str, Reference]] = {
        choice.of: {} for choice in question.choices if choice.of is not None
    }
    for index in picked:
        choice = question.choices[index]
        if choice.link is not None and choice.of is not None:
            confirmed[choice.of].setdefault(
                choice.link[0], Reference(*choice.link, declared=False, confirmed=True)
            )
    profiles = dict(found.profiles)
    for table, references in confirmed.items():
        profile: TableProfile = profiles[table]
        profiles[table] = dataclasses.replace(
            profile, references=(*profile.references, *references.values())
        )
    return dataclasses.replace(found, profiles=profiles, asked=found.asked | set(confirmed))


@dataclasses.dataclass(frozen=True, slots=True)
class Catalogued:
    """What an approved catalog added to a survey."""

    found: Survey
    #: The links taken, as ``table.column -> table.column``.
    taken: tuple[str, ...]
    #: Links the catalog states that the data here does not bear out.
    refused: tuple[str, ...]


async def with_catalog(
    profiler: TableProfiler, found: Survey, edges: Sequence[JoinEdge]
) -> Catalogued:
    """``found`` with the links an approved catalog states where the database declares none.

    ``edges`` are the catalog's verified relationships, many side first
    (``relationship_edges``). The catalog was checked against the data when it
    was analysed; this database may not be that one, so each link is checked
    again here: every value of the column must be a key of the other table.
    A column the database already links is left as the database says.
    """
    profiles = dict(found.profiles)
    taken: list[str] = []
    refused: list[str] = []
    for edge in edges:
        holder = profiles.get(edge.table)
        target = profiles.get(edge.ref_table)
        if holder is None or target is None:
            continue
        if any(r.column == edge.column for r in holder.references):
            continue
        if edge.column not in {c.name for c in holder.columns} or edge.ref_column not in {
            c.name for c in target.columns
        }:
            continue
        said = f"{edge.table}.{edge.column} -> {edge.ref_table}.{edge.ref_column}"
        try:
            values, missing = await profiler.missing_from(
                edge.table, edge.column, edge.ref_table, edge.ref_column
            )
        except TableProfileError:
            refused.append(said)
            continue
        if not values or missing:
            refused.append(said)
            continue
        reference = Reference(
            edge.column, edge.ref_table, edge.ref_column, declared=False, catalogued=True
        )
        profiles[edge.table] = dataclasses.replace(
            holder, references=(*holder.references, reference)
        )
        taken.append(said)
    return Catalogued(dataclasses.replace(found, profiles=profiles), tuple(taken), tuple(refused))
