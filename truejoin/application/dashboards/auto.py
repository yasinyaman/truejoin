"""Finding a dashboard in a database: the questions, in order, and the draft they make.

The one walk the command line (`truejoin dashboard auto`) and the console take.
What is asked comes from the data: a fact table among the candidates, what
hangs on what where no key says, which rows count, which date, and what to
break the amounts down by. Whoever drives the walk answers through ``ask``;
an answer of ``None`` leaves that question open, and the draft takes what
was assumed. Nothing is written and nothing is certified here.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from truejoin.application.dashboards.asking import with_effects
from truejoin.application.dashboards.discovery import FactCandidate, Survey, survey
from truejoin.application.dashboards.drafting import (
    DIMENSIONS,
    Breakdown,
    draft,
    offered_breakdowns,
    with_breakdowns,
)
from truejoin.application.dashboards.linking import (
    open_columns,
    open_links,
    with_catalog,
    with_document,
    with_links,
)
from truejoin.application.dashboards.service import Dashboards
from truejoin.domain.catalog.catalog import (
    CatalogStatus,
    DatabaseCatalog,
    TableReviewStatus,
    relationship_edges,
)
from truejoin.domain.dashboards.checks import CheckReport
from truejoin.domain.dashboards.pattern import Pattern
from truejoin.domain.dashboards.profile import Profile
from truejoin.domain.dashboards.questions import (
    Choice,
    Question,
    afterwards,
    answered,
    follows,
)
from truejoin.ports.database import DatabaseGateway
from truejoin.ports.table_profiler import TableProfiler

#: An answer: the choices picked (indices), or None to leave the question open.
Ask = Callable[[Question], Awaitable[list[int] | None]]
#: Asked again when an answer cannot be taken as it is, with why.
AskAgain = Callable[[Question, str], Awaitable[list[int]]]


class DiscoveryError(ValueError):
    """Nothing to draft from, or a table that is not among the candidates."""


@dataclass(frozen=True)
class Discovery:
    """What the walk found: the draft, what its checks said, and what was answered."""

    survey: Survey
    chosen: FactCandidate
    profile: Profile
    report: CheckReport
    #: How many questions the person answered (a question left open is not one).
    interventions: int
    #: What each open question was about, in the order they were left open.
    left_open: tuple[str, ...]
    notes: tuple[str, ...] = ()
    #: Breakdowns found that the profile does not use.
    others: tuple[str, ...] = field(default_factory=tuple)

    @property
    def can_certify(self) -> bool:
        """Every question answered and no check says stop."""
        return not self.left_open and not self.report.stops


def table_question(candidates: Sequence[FactCandidate]) -> Question:
    """Which fact table a dashboard is made from, as a question like the others."""
    return Question(
        about="table",
        ask="Which table is the dashboard made from?",
        choices=tuple(Choice(label=c.table, effect="; ".join(c.reasons)) for c in candidates),
    )


def breakdowns_question(offered: Sequence[Breakdown], current: Sequence[str]) -> Question:
    """What the amounts are broken down by: the draft's own are ticked."""
    return Question(
        about="breakdowns",
        ask=f"What should the amounts be broken down by (at most {DIMENSIONS})?",
        choices=tuple(
            Choice(label=f"{b.title}: {b.expr}", effect=f"{b.values} values") for b in offered
        ),
        assumed=tuple(i for i, b in enumerate(offered) if b.expr in current),
        several=True,
    )


def catalog_names(catalog: DatabaseCatalog | None, languages: Sequence[str]) -> dict[str, str]:
    """An approved catalog's names for its reviewed tables, in the first of ``languages`` each has."""
    if catalog is None or catalog.status != CatalogStatus.approved:
        return {}
    reviewed = (TableReviewStatus.approved, TableReviewStatus.modified)
    names: dict[str, str] = {}
    for table, entry in catalog.tables.items():
        if entry.review_status not in reviewed:
            continue
        said = next(
            (
                entry.human_name.texts.get(lang)
                for lang in languages
                if entry.human_name.texts.get(lang)
            ),
            None,
        )
        if said and said.strip():
            names[table] = said.strip()
    return names


async def _no_retry(question: Question, why: str) -> list[int]:
    raise DiscoveryError(why)


async def discover(  # noqa: C901, PLR0912, PLR0913 - one walk, top to bottom
    dashboards: Dashboards,
    profiler: TableProfiler,
    gateway: DatabaseGateway,
    *,
    pattern: Pattern,
    dialect: str,
    languages: Sequence[str],
    ask: Ask,
    pick_table: Ask | None = None,
    ask_again: AskAgain = _no_retry,
    table: str | None = None,
    breakdowns: bool = True,
    surveyed: Callable[[Survey], None] = lambda found: None,
    catalog: DatabaseCatalog | None = None,
) -> Discovery:
    """Survey the database, ask what it cannot say, and check the draft.

    ``pick_table`` chooses among several candidates (``ask`` when not given);
    None from it, or one candidate only, takes the first. ``surveyed`` sees
    the survey before anything is asked. ``breakdowns`` False leaves the
    draft's breakdowns as they are, without asking. ``catalog`` is the
    database's catalog as Truejoin keeps it: when it is approved, its verified
    relationships link columns the database declares nothing for (each checked
    against the data here first) and its tables' names title the breakdowns.
    A draft is not read.

    Raises:
        DiscoveryError: No candidate, or ``table`` is not among them.
        DraftError: When no draft can be made of the chosen table.
    """
    found = await survey(profiler)
    read: list[str] = []
    names = catalog_names(catalog, languages)
    if catalog is not None and catalog.status == CatalogStatus.approved:
        added = await with_catalog(
            profiler, found, relationship_edges(catalog.database_name, catalog)
        )
        found = added.found
        read.append(
            f"Truejoin's approved catalog was read: {len(added.taken)} link(s) the database "
            f"does not declare ({', '.join(added.taken) or 'none needed'}), "
            f"{len(names)} table name(s)."
        )
        read += [
            f"The catalog's link {said} is not borne out by the data here: not used."
            for said in added.refused
        ]
    elif catalog is not None:
        read.append(
            "Truejoin's catalog of this database is a draft: not read until it is approved."
        )
    found = dataclasses.replace(found, notes=(*found.notes, *read))
    surveyed(found)
    if not found.candidates:
        raise DiscoveryError("No table with an amount and a date was found: nothing to draft from.")

    interventions = 0
    if table is not None:
        named = next((c for c in found.candidates if c.table == table), None)
        if named is None:
            raise DiscoveryError(f"'{table}' is not among the candidates above")
        chosen = named
    elif len(found.candidates) == 1:
        chosen = found.candidates[0]
    else:
        picked_table = await (pick_table or ask)(table_question(found.candidates))
        chosen = found.candidates[picked_table[0] if picked_table else 0]
        interventions += picked_table is not None

    left_open: list[str] = []

    async def put(question: Question) -> list[int] | None:
        picked = await ask(question)
        if picked is None:
            left_open.append(question.about)
        return picked

    # Where the database does not say what hangs on what, that is asked first:
    # the draft is made from the answers, not from a guess.
    for question in await open_links(profiler, found, chosen):
        picked = await put(question)
        if picked is None:
            picked = list(question.assumed)
        else:
            interventions += 1
        chosen = with_document(found, chosen, question, picked)
    for question in await open_columns(profiler, found, chosen):
        picked = await put(question)
        if picked is None:
            picked = list(question.assumed)
        else:
            interventions += 1
        found = with_links(found, question, picked)

    made = await draft(
        profiler, found, chosen, pattern=pattern, dialect=dialect, languages=languages,
        compiler=dashboards.compiler, source=gateway, names=names,
    )  # fmt: skip
    profile = made.profile
    waiting = list(made.questions)
    last: Question | None = None
    while waiting:
        question = await with_effects(dashboards.compiler, gateway, profile, waiting.pop(0))
        picked = await put(question)
        if picked is None:
            continue
        interventions += 1
        profile = answered(profile, question, picked)
        waiting[:0] = follows(question, picked)
        last = afterwards(question, picked, last)
        if not waiting and last is not None:
            waiting, last = [last], None

    # Which breakdowns the dashboard shows is a choice the data does not settle:
    # the four the draft ranked first are ticked, the person may swap any.
    offered = offered_breakdowns(made.breakdowns)
    if offered and breakdowns:
        current = [r.expr for n, r in profile.roles.items() if n.startswith("dimension_")]
        question = breakdowns_question(offered, current)
        picked_dims = await ask(question) or []
        while len(picked_dims) > DIMENSIONS:
            picked_dims = await ask_again(question, f"At most {DIMENSIONS}.")
        if sorted(offered[i].expr for i in picked_dims) != sorted(current):
            profile = with_breakdowns(profile, [offered[i] for i in picked_dims])
            interventions += 1

    facts = await dashboards.facts(gateway, profile)
    report = await dashboards.checker().check(profile, gateway, facts)
    used = [r.expr for r in profile.roles.values()]
    return Discovery(
        survey=found,
        chosen=chosen,
        profile=profile,
        report=report,
        interventions=interventions,
        left_open=tuple(left_open),
        notes=tuple(made.notes),
        others=tuple(b.expr for b in made.breakdowns if b.expr not in used),
    )
