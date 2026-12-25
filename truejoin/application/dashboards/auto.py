"""Finding a dashboard in a database: the questions, in order, and the draft they make.

The one walk the command line (`truejoin dashboard auto`) and the console take.
What is asked comes from the data: a fact table among the candidates, what
hangs on what where no key says, which rows count, which date, and what the
dashboard should answer (``menu.py``). Whoever drives the walk answers through ``ask``;
an answer of ``None`` leaves that question open, and the draft takes what
was assumed. Nothing is written and nothing is certified here.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from truejoin.application.dashboards.asking import (
    currency_question,
    with_currency,
    with_effects,
)
from truejoin.application.dashboards.discovery import FactCandidate, Survey, survey
from truejoin.application.dashboards.drafting import draft, offered_breakdowns
from truejoin.application.dashboards.linking import (
    open_columns,
    open_links,
    with_catalog,
    with_document,
    with_links,
)
from truejoin.application.dashboards.matching import told_of
from truejoin.application.dashboards.menu import menu_for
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
    Answered,
    Choice,
    Question,
    Unanswered,
    afterwards,
    answered,
    follows,
    kept_answer,
    picked_again,
)
from truejoin.ports.database import DatabaseGateway
from truejoin.ports.profile_store import StoredProfile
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
    #: What was answered, in order, to be kept with the profile.
    answers: tuple[Answered, ...] = ()

    @property
    def can_certify(self) -> bool:
        """Every question answered and no check says stop."""
        return not self.left_open and not self.report.stops


class Resumed:
    """A kept profile's answers, given again for as long as the database asks the same.

    From the first question they do not answer on, a person is asked. The menu always
    is: it is what a change is about, and ``ticked`` says what the dashboard shows now.
    """

    def __init__(self, stored: StoredProfile) -> None:
        self._table = stored.profile.fact.table
        self._left = [a for a in stored.answers if a.about != "menu"]
        menu = next((a for a in stored.answers if a.about == "menu"), None)
        self.menu = menu.labels if menu else ()
        #: What was written it should tell, and what of that it does not.
        self.need = menu.need if menu else ""
        self.unanswered = menu.unanswered if menu else ()

    def picked(self, question: Question) -> list[int] | None:
        if question.about == "table":
            return [i for i, c in enumerate(question.choices) if c.label == self._table] or None
        if question.about == "menu" or not self._left:
            return None
        picked = picked_again(question, self._left.pop(0))
        if picked is None:
            self._left.clear()
        return picked

    def ticked(self, question: Question) -> tuple[int, ...]:
        """The menu's lines the dashboard shows now; its usual ones when none is offered."""
        now = tuple(i for i, c in enumerate(question.choices) if c.label in self.menu)
        return now or question.assumed


def table_question(candidates: Sequence[FactCandidate]) -> Question:
    """Which fact table a dashboard is made from, as a question like the others."""
    return Question(
        about="table",
        ask="Which table is the dashboard made from?",
        choices=tuple(Choice(label=c.table, effect="; ".join(c.reasons)) for c in candidates),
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


def with_need(done: Discovery, need: str, unanswered: Sequence[Unanswered]) -> Discovery:
    """``done`` with what the person wrote they need kept beside the menu's answer."""
    return dataclasses.replace(
        done,
        answers=tuple(
            dataclasses.replace(a, need=need, unanswered=tuple(unanswered))
            if a.about == "menu"
            else a
            for a in done.answers
        ),
    )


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
    menu: bool = True,
    surveyed: Callable[[Survey], None] = lambda found: None,
    catalog: DatabaseCatalog | None = None,
) -> Discovery:
    """Survey the database, ask what it cannot say, and check the draft.

    ``pick_table`` chooses among several candidates (``ask`` when not given);
    None from it, or one candidate only, takes the first. ``surveyed`` sees
    the survey before anything is asked. ``menu`` False leaves the draft's
    breakdowns, the pattern's charts and the amount's currency as they are, without asking. ``catalog`` is the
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
    answers: list[Answered] = []

    async def put(question: Question) -> list[int] | None:
        picked = await ask(question)
        if picked is None:
            left_open.append(question.about)
        else:
            answers.append(kept_answer(question, picked))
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

    # Bare numbers are no answer to "how much", and only a person can say which money.
    money = currency_question(profile, languages[0]) if menu else None
    if money is not None:
        said = await ask(money)
        if said is not None:
            answers.append(kept_answer(money, said))
        if said is not None and said != list(money.assumed):
            profile = with_currency(profile, money, said)
            interventions += 1

    # What the dashboard answers is a choice the data does not settle: what the
    # pattern draws by itself comes ticked.
    if menu:
        breakdowns = offered_breakdowns(made.breakdowns)
        offer = await menu_for(dashboards.compiler, gateway, pattern, profile, breakdowns)
        told = told_of(found.profiles, profile, breakdowns)
        offer = dataclasses.replace(offer, question=dataclasses.replace(offer.question, told=told))
        said = await ask(offer.question)
        picks = list(offer.question.assumed) if said is None else said
        while (why := offer.problem(picks)) is not None:
            picks = await ask_again(offer.question, why)
        answers.append(kept_answer(offer.question, picks))
        profile = offer.applied(pattern, profile, picks)
        interventions += sorted(picks) != sorted(offer.question.assumed)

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
        answers=tuple(answers),
    )
