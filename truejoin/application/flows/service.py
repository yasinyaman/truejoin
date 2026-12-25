"""Certified flows of one installation: checking one, certifying it, and reading its figures.

Put together by the composition root, and reached from the container by the routes and the
commands. A read goes one way: the kept, certified flow of a name; whether the connected
database is still the one it was certified on; then the figures, at the source: in one
statement where the compiler says the flow's engine is asked so, and otherwise, or when that
one failed, in one aggregate for each. A history, what stood at several moments, is one
statement on every engine. Nothing is loaded into the analytics store, and nothing here holds it.

Where a flow is drawn may be saved, by whoever its caller lets: beside what was certified and
never in it, through the same door as a look (:meth:`Flows.redraw`).

Who may ask is not decided here: the figures are of every row, so whoever serves them
refuses a caller row rules apply to, and says of each flow, by the columns it reads, whether
the caller may have it (``may_read``; ``http/routes/flows.py``).

A database is looked up by its name at each call. The list changes while the server runs,
so none of it is kept.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import (
    AsyncIterator,
    Callable,
    Coroutine,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import asynccontextmanager, contextmanager
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from truejoin.application.dashboards.service import DIALECT_OF, facts_of
from truejoin.application.flows.ahead import Ahead
from truejoin.application.flows.checker import FlowChecker
from truejoin.application.flows.patience import in_time
from truejoin.application.flows.reuse import Reusable, fingerprint_here, reusable_here
from truejoin.application.flows.statements import STATEMENTS_KEPT, Statements
from truejoin.application.settings import DatabaseConfig, Settings
from truejoin.domain.dashboards.fingerprint import Match
from truejoin.domain.flows.checks import SHARES, CheckReport, CheckResult, Shares, blocking
from truejoin.domain.flows.clock import FlowClock
from truejoin.domain.flows.figures import (
    FlowFigures,
    Given,
    GoalGiven,
    LateGiven,
    PastMoment,
    given,
    given_count,
    in_order,
)
from truejoin.domain.flows.flow import Flow, FlowError, Layout, View
from truejoin.domain.flows.layout import (
    FARTHEST,
    LANE,
    LAYER,
    Move,
    Position,
    laid_out,
    over_another,
    overlap,
    placed,
    within_reach,
)
from truejoin.domain.flows.passed import PassedBy
from truejoin.domain.flows.presets import Presets, is_preset_name, no_name, sources_of
from truejoin.domain.flows.rules import DEFAULTS, quoted
from truejoin.domain.flows.windows import Unit, windows_back
from truejoin.domain.gateway.table_filter import select_tables
from truejoin.ports.database import DatabaseGateway, DatabaseGatewayFactory
from truejoin.ports.flow_presets import FlowPresets
from truejoin.ports.flow_sql import (
    CompiledFlow,
    FlowCheckCompiler,
    FlowQuery,
    FlowSqlCompiler,
    FlowSqlError,
    HistoryRead,
)
from truejoin.ports.flow_store import FlowStore, FlowStoreError, StoredFlow
from truejoin.ports.table_profiler import TableProfiler

logger = logging.getLogger(__name__)

#: How many reads of flow figures ask a source at once in this process. Small and fixed: one
#: read is some ten aggregates over whole tables, in one statement or in as many, and what that costs a source has not been
#: measured (docs/plans/flows/ANALIZ.md 5.10).
READS_AT_ONCE = 2
#: How many lists of flows and looks at one read a source's catalog at once. Places of their
#: own, so that figures that take minutes do not keep a list from being shown, nor a list the
#: figures; each has a connection of its own, so they are few as well.
LOOKS_AT_ONCE = 4
#: How long one more waits for its turn before it is told the server is busy.
WAIT_SECONDS = 5.0
#: How long one thing asked of a source may take before it is given up: connecting, what its
#: catalog says of the tables, one statement of figures, and letting go.
QUERY_SECONDS = 30.0
#: How long a source that did not give a whole read in one statement is not asked for that one
#: again. Trying costs a read up to ``QUERY_SECONDS``, and not trying costs one of a source
#: that is well again the statement a figure, some five times as long: ten minutes keeps both
#: rare. Chosen, not measured (docs/plans/flows/spike/fallback-memory).
FALL_BACK_FOR = timedelta(minutes=10)
#: How long a failure must have been waited for to be remembered. Chosen, not measured.
FALL_BACK_WORTH = timedelta(seconds=1)
#: How many such failures one service remembers, each a few words long: as many as the flows
#: whose statements it keeps. The oldest goes first, and costs one more try.
FALL_BACKS_KEPT = STATEMENTS_KEPT

#: The most days, or calendar months, between two moments of a history, and the most moments it
#: is of: a quarter, and a year of weeks. What a history takes goes by how many moments it is of
#: and not by how far apart they are: measured on PostgreSQL alone, eight days, weeks and months
#: and 53 days (docs/plans/flows/spike/history, spike/time).
MOST_DAYS_APART = 92
MOST_MONTHS_APART = 3
MOST_MOMENTS = 53
_MOST_APART: Mapping[Unit, int] = {"days": MOST_DAYS_APART, "months": MOST_MONTHS_APART}
#: How far apart they are where nobody says: a week, or a month.
_APART: Mapping[Unit, int] = {"days": 7, "months": 1}

#: What a position is, as a refusal says it.
_REACH = f"two finite numbers from -{FARTHEST:.0f} to {FARTHEST:.0f}"
#: From before any row to after any: every move a source has seen.
_EVER = (datetime(1900, 1, 1), datetime(2100, 1, 1))
#: A flow's name is the last part of its address.
_ADDRESS = re.compile(r"\w[\w .-]{0,99}")
#: A database, a definition by all of its digest, and which view of it.
OneStatement = tuple[str, str, View]
#: Whether whoever asks may have what is read from these columns, by table.
MayRead = Callable[[Mapping[str, frozenset[str]]], bool]


def is_address(name: str) -> bool:
    """Whether a flow may be called ``name``."""
    return _ADDRESS.fullmatch(name) is not None


class FlowRefusedError(RuntimeError):
    """Something asked of a flow that is refused. Its words never hold SQL or a source's error."""


class FlowUnknownError(FlowRefusedError):
    """No flow of that name is kept."""


class FlowAlteredError(FlowRefusedError):
    """The kept flow of that name is not what was certified: its file was changed by hand."""


class FlowMisfitError(FlowRefusedError):
    """The database is not, or is no longer, one the flow was certified on."""


class FlowWithheldError(FlowRefusedError):
    """The flow reads a column that whoever asks may not see. Does not say which."""


class FlowWindowError(FlowRefusedError):
    """A window no figure can be read for."""


class FlowPastlessError(FlowRefusedError):
    """A history asked of a flow that has none: it is read from today's states."""


class FlowDrawingError(FlowRefusedError):
    """Positions the flow cannot be drawn by."""


class FlowReplacedError(FlowRefusedError):
    """The flow was certified anew while where it is drawn was being changed."""


class FlowUnsavedError(FlowRefusedError):
    """The store could not change where the flow is drawn. Its own words, with no path."""


class FlowBusyError(FlowRefusedError):
    """As many reads as may run at once are running."""


class FlowSourceError(FlowRefusedError):
    """The source database did not answer. Says the kind of its error and not the words."""


class DatabaseUnsaidError(FlowRefusedError):
    """No database was named, and there is not exactly one."""


@dataclass(frozen=True, slots=True)
class Resolved:
    """A flow with every rule it is counted by, and where each came from."""

    flow: Flow
    rules_from: Mapping[str, str]
    #: What became of the preset it names, when that cannot be used and nothing is taken
    #: from it: the definition says every rule itself.
    without: str | None = None


@dataclass(frozen=True, slots=True)
class Checked:
    """What the checks said, and when and by which clock they were asked."""

    report: CheckReport
    at: datetime
    #: On the flow's own clock where it says one. Where it says none, which zone the
    #: database's is in is not known, and there is no other than this server's.
    offset_minutes: int = 0
    #: The shares it was graded by.
    shares: Shares = SHARES
    #: The clock ``at`` is on; None: this server's.
    clock: FlowClock | None = None


class FlowBlockedError(FlowRefusedError):
    """A flow that is not certified, and the checks that keep it from being."""

    def __init__(self, checked: Checked, blocked_by: tuple[CheckResult, ...]) -> None:
        super().__init__(f"checks say stop: {', '.join(sorted({r.name for r in blocked_by}))}")
        self.checked = checked
        self.blocking = blocked_by


@dataclass(frozen=True, slots=True)
class Unfinished:
    """A step that failed after the flow was kept, and so after it took effect."""

    step: Literal["remove"]
    #: The kept flow the step was about.
    stored: StoredFlow
    #: The kind of the error.
    kind: str
    #: What to tell a person: the store's own words, or the kind again.
    why: str


@dataclass(frozen=True, slots=True)
class CertifiedFlow:
    stored: StoredFlow
    checked: Checked
    #: The kept flows it took the place of: others of its name, or its definition under another.
    replaced: tuple[StoredFlow, ...] = ()
    #: What could not be done once it was kept: it is certified all the same.
    unfinished: tuple[Unfinished, ...] = ()
    #: As :attr:`Resolved.without`.
    without: str | None = None


@dataclass(frozen=True, slots=True)
class FlowReading:
    stored: StoredFlow
    figures: FlowFigures
    #: What they are by.
    by: View = "stage"


@dataclass(frozen=True, slots=True)
class FlowHistory:
    stored: StoredFlow
    #: The least number of things a figure is given about.
    least: int
    #: Oldest first.
    moments: tuple[PastMoment, ...]
    by: View = "stage"
    #: How many of its unit, days or months, lie between two moments.
    every: int = 7

    @property
    def count(self) -> int:
        """How many figures there are, those held back too."""
        return sum(moment.count for moment in self.moments)


@dataclass(frozen=True)
class Flows:
    #: The container's own, whose databases are added and taken away in place.
    settings: Settings
    gateways: DatabaseGatewayFactory
    compiler: FlowSqlCompiler
    checks: FlowCheckCompiler
    profiler_for: Callable[[DatabaseGateway, Any], TableProfiler]
    store: FlowStore
    read_flow: Callable[[str, str], Flow]
    write_flow: Callable[[Flow], str]
    #: Where the presets definitions name are looked up. None: there are none, and a
    #: definition that names one is refused.
    presets: FlowPresets | None = None
    #: The moment a check reads the stages at and a failure is remembered from, by this
    #: server's clock.
    clock: Callable[[], datetime] = datetime.now
    slots: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(READS_AT_ONCE))
    looks: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(LOOKS_AT_ONCE))
    wait_seconds: float = WAIT_SECONDS
    query_seconds: float = QUERY_SECONDS
    #: What the compiler made of the kept flows: this service's own, and gone with it.
    statements: Statements = field(init=False, repr=False, compare=False)
    #: Writes them before anybody asks, once the server answers.
    ahead: Ahead = field(init=False, repr=False, compare=False)
    #: When a whole read in one statement last came to nothing after a wait, by
    #: :func:`_one_statement`, the oldest first. As the statements, gone with the service. Touched on the server's
    #: loop alone, and never across a wait.
    fell_back: dict[OneStatement, datetime] = field(
        init=False, repr=False, compare=False, default_factory=dict
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "statements", Statements(self.compiler))
        object.__setattr__(self, "ahead", Ahead(self.kept, self.statements))

    # -- what is kept --------------------------------------------------------------

    def kept(self) -> list[StoredFlow]:
        """The certified flows, newest first: one of each name, the newest.

        Reads every kept file: a caller on the server's loop asks from a thread.
        """
        newest: dict[str, StoredFlow] = {}
        found = self.store.all()
        self.statements.keep_only(stored.flow for stored in found)
        for stored in found:
            newest.setdefault(stored.flow.name, stored)
        return list(newest.values())

    def altered(self) -> list[StoredFlow]:
        """Kept flows whose files were changed by hand, so that nobody certified what they say."""
        return self.store.altered()

    def kept_as(self, name: str) -> StoredFlow:
        """The certified flow called ``name``.

        Raises:
            FlowUnknownError: There is none.
            FlowAlteredError: There was one, and its file was changed by hand.
        """
        for stored in self.kept():
            if stored.flow.name == name:
                return stored
        if any(stored.flow.name == name for stored in self.altered()):
            raise FlowAlteredError(
                f"The file of the flow '{name}' was changed by hand since it was certified: "
                "it is a draft, and has to be certified again"
            )
        raise FlowUnknownError(f"No certified flow is called '{name}'")

    # -- what a flow is counted by --------------------------------------------------

    def resolved(self, flow: Flow) -> Resolved:
        """``flow`` with every rule it is counted by: the defaults, its preset's, its own.

        What is kept was resolved when it was certified, and is not looked up again. The
        presets are read each time, and only for a flow that names one: a caller on the
        server's loop asks from a thread.

        A definition that says every rule itself, as ``flow show`` prints one, takes nothing
        from the preset it names: that one need not be there any more.

        Raises:
            FlowError: It leaves a rule to a preset there is none of, or that cannot be used.
        """
        if flow.preset is None:
            return Resolved(flow.resolved(), sources_of(flow.rules))
        if not is_preset_name(flow.preset):
            raise FlowError(f"preset: {no_name(flow.preset)}")
        found = Presets() if self.presets is None else self.presets.found()
        if flow.preset not in found.usable:
            if flow.rules.keys() == DEFAULTS.keys():
                without = found.what_of(flow.preset)
                return Resolved(flow.resolved({}), sources_of(flow.rules), without)
            raise FlowError(f"preset: {found.why_not(flow.preset)}")
        return Resolved(
            flow.resolved(found.rules_of(flow.preset)),
            sources_of(flow.rules, found.sources_of(flow.preset)),
        )

    def ruled_otherwise(self, flow: Flow) -> dict[str, tuple[str | int, str | int]]:
        """The rules of a resolved ``flow`` that are not those of the certified flow of its
        name: each setting with its value here and there. None where nothing is certified."""
        kept = self._certified_as(flow.name)
        if kept is None:
            return {}
        here, there = asdict(flow.counted_by), asdict(kept.counted_by)
        return {name: (here[name], there[name]) for name in here if here[name] != there[name]}

    def gathered_otherwise(self, flow: Flow) -> Flow | None:
        """The certified flow of ``flow``'s name, where the places the two say are not the
        same. None where they are, or nothing is certified."""
        kept = self._certified_as(flow.name)
        if kept is None or _said_places(kept) == _said_places(flow):
            return None
        return kept

    def aimed_otherwise(self, flow: Flow) -> Flow | None:
        """The certified flow of ``flow``'s name, where the goals of the two are not the same.
        None where they are, or nothing is certified."""
        kept = self._certified_as(flow.name)
        return None if kept is None or kept.goal == flow.goal else kept

    def clocked_otherwise(self, flow: Flow) -> Flow | None:
        """The certified flow of ``flow``'s name, where the clocks of the two are not the same.
        None where they are, or nothing is certified."""
        kept = self._certified_as(flow.name)
        return None if kept is None or kept.clock == flow.clock else kept

    def _now(self, flow: Flow) -> datetime:
        """Now, on the clock ``flow`` is read by; on this server's where it says none."""
        return self.clock() if flow.clock is None else flow.clock.on(self.clock())

    def drawn_over(self, flow: Flow) -> list[tuple[str, str]]:
        """Stages, and then places, that ``flow`` as a file brings it draws over another one:
        over one it says too, or one that stands there in the certified flow of its name."""
        kept = self._certified_as(flow.name)
        had, says = kept.layout if kept else Layout(), flow.layout
        found = []
        for names, before, said in (
            (flow.stands_in("stage"), had.positions, says.positions),
            (
                list(flow.places) if flow.says_places else [],
                had.place_positions,
                says.place_positions,
            ),
        ):
            known = {**before, **said}
            found += over_another({name: known[name] for name in names if name in known}, said)
        return found

    def _certified_as(self, name: str) -> Flow | None:
        return next((one.flow for one in self.kept() if one.flow.name == name), None)

    @property
    def shares(self) -> Shares:
        """The shares of a whole the checks of this installation warn and stop from."""
        return self.settings.settings.flows.checks.shares

    # -- which database ------------------------------------------------------------

    def database(self, name: str | None = None) -> DatabaseConfig:
        """The database called ``name``; the only one there is when none is named.

        Raises:
            DatabaseNotConfiguredError: There is none of that name.
            DatabaseUnsaidError: None is named, and there is not exactly one.
        """
        if name is not None:
            return self.settings.database(name)
        if len(self.settings.databases) != 1:
            raise DatabaseUnsaidError("Say which database")
        return self.settings.databases[0]

    @asynccontextmanager
    async def _opened(self, config: DatabaseConfig) -> AsyncIterator[DatabaseGateway]:
        """A connection to ``config``, let go on the way out.

        Flows only read: with the read-only account when there is one.

        Raises:
            FlowSourceError: Whatever goes wrong at the source, here or while it is used.
        """
        with _naming(config.name):
            gateway = self.gateways.create(config.readonly_config() or config)
            try:
                await self._in_time(gateway.connect())
                yield gateway
            finally:
                await self._in_time(gateway.disconnect())

    async def _in_time[T](self, asked: Coroutine[Any, Any, T]) -> T:
        """What a source answers, given up when it takes too long."""
        return await in_time(asked, self.query_seconds)

    def _refuse_withheld(self, flow: Flow, config: DatabaseConfig) -> None:
        """Refuse a flow over a table this server serves to nobody: its figures would."""
        served = select_tables(
            flow.tables, config.included_tables, self.settings.settings.excluded_tables
        )
        if len(served) != len(flow.tables):
            raise FlowMisfitError(
                f"The flow {quoted(flow.name)} reads a table this server does not serve "
                "(settings.excluded_tables, or the database's included_tables)"
            )

    # -- checking and certifying ---------------------------------------------------

    async def check(self, flow: Flow, database: str) -> Checked:
        """Ask ``database`` whether ``flow`` reads it right. Changes nothing.

        Raises:
            FlowRefusedError: The flow is not for this database, or cannot be asked of it; or
                it says a position nothing can be drawn at.
            FlowSqlError: It names what the database does not have, or says more than it may.
            FlowError: As :meth:`resolved`.
        """
        _refuse_out_of_reach(flow)
        flow = (await asyncio.to_thread(self.resolved, flow)).flow
        config = self._for(flow, database)
        async with self._opened(config) as gateway:
            return await self._checked(flow, gateway, config)

    async def certify(
        self,
        flow: Flow | Resolved,
        database: str,
        *,
        by: str,
        accepted: frozenset[str] = frozenset(),
    ) -> CertifiedFlow:
        """Certify ``flow`` as it reads now, once its checks pass, and keep it.

        Whoever told a person the rules first hands in what :meth:`resolved` gave: the presets
        are not read again, so what is certified is what was told.

        Every stage gets a position: the one the file brings, else the one it had in the
        kept flow of the same name, else a free one among those. So does every place, when
        the flow says any; and a pictogram the file does not bring is the kept flow's, if that
        has one. Every other kept flow of
        the name is then removed: a name stands for one certified definition. What
        fails from there on is told (``unfinished``) and not raised, since the flow is
        kept by then and whoever asked has to record that.

        Raises:
            FlowBlockedError: A check says stop and is not accepted, or was not answered.
            FlowRefusedError, FlowSqlError, FlowError: As :meth:`check`.
            FlowStoreError: It cannot be kept.
        """
        given = flow.flow if isinstance(flow, Resolved) else flow
        if not is_address(given.name):
            raise FlowRefusedError(
                "A flow's name is part of its address: letters, digits, spaces, '_', '-' and "
                "'.', starting with a letter or digit, at most 100"
            )
        _refuse_out_of_reach(given)
        found = flow if isinstance(flow, Resolved) else await asyncio.to_thread(self.resolved, flow)
        flow = found.flow
        config = self._for(flow, database)
        async with self._opened(config) as gateway:
            checked = await self._checked(flow, gateway, config)
            blocked_by = blocking(checked.report, accepted)
            if blocked_by:
                raise FlowBlockedError(checked, blocked_by)
            here = await self._in_time(
                fingerprint_here(self.statements, self.profiler_for(gateway, config), flow)
            )
            if here is None:
                raise FlowMisfitError(
                    f"The flow {quoted(flow.name)} reads what is no longer in the database"
                )
            moves = await self._moves(await self.statements.of(flow), gateway)
        others = [*self.store.all(), *self.store.altered()]
        before = self._certified_as(flow.name)
        now = datetime.now(UTC)
        certified = _placed(flow, before, moves).certify(
            by=by, at=now, accepted=tuple(r.name for r in checked.report.stops)
        )
        # A flow that says no rule is kept as it always was: each is the default.
        stored = self.store.save(
            certified,
            here,
            now,
            found.rules_from if flow.rules else None,
            PassedBy.of(flow, checked.shares),
        )
        unfinished = []
        for other in others:
            if other.name != stored.name and other.flow.name == flow.name:
                try:
                    self.store.remove(other.name)
                except Exception as error:
                    kind = type(error).__name__
                    why = str(error) if isinstance(error, FlowStoreError) else kind
                    unfinished.append(Unfinished("remove", other, kind, why))
        # Another definition of this name, or this definition under another name: the store
        # keeps one file for a definition. Both the same is this flow, certified before.
        replaced = tuple(
            other
            for other in others
            if (other.name == stored.name) != (other.flow.name == flow.name)
        )
        return CertifiedFlow(stored, checked, replaced, tuple(unfinished), found.without)

    def _for(self, flow: Flow, database: str) -> DatabaseConfig:
        config = self.database(database)
        dialect = DIALECT_OF.get(config.type.lower())
        if dialect != flow.dialect:
            raise FlowMisfitError(
                f"The flow {quoted(flow.name)} is written for {flow.dialect} and the database is "
                f"{config.type}"
            )
        self._refuse_withheld(flow, config)
        return config

    async def _checked(
        self, flow: Flow, gateway: DatabaseGateway, config: DatabaseConfig
    ) -> Checked:
        if flow.says_places:  # that it can be read by them is known before it is certified
            await self.statements.of(flow, "place")
        at, least, shares = self._now(flow), self.settings.settings.flows.min_group, self.shares
        if flow.clock is not None:
            await self._in_time(_keeps_dates(self.profiler_for(gateway, config), flow))
        schema = await self._in_time(facts_of(gateway, flow.tables))
        report = await FlowChecker(self.checks).check(
            flow,
            gateway,
            at=at,
            offset_minutes=0,
            least=least,
            shares=shares,
            schema=schema,
        )
        return Checked(report, at, shares=shares, clock=flow.clock)

    async def reads(self, flow: Flow) -> Mapping[str, frozenset[str]]:
        """Every column ``flow`` names, by table: those of its conditions, dates, shares and
        units too. Asks no database.

        Raises:
            FlowSqlError: Its SQL cannot be written.
        """
        return (await self.statements.of(flow)).touched

    async def _moves(self, compiled: CompiledFlow, gateway: DatabaseGateway) -> list[Move]:
        """Every move the source has seen; none for a flow of today's states."""
        if ("transitions", None) not in compiled.queries:
            return []
        ask = _Asking(compiled, gateway, *_EVER, self.query_seconds)
        return list(await ask.by_move("transitions"))

    # -- reading -------------------------------------------------------------------

    async def fitting(self, database: str, may_read: MayRead | None = None) -> list[Reusable]:
        """The certified flows that fit ``database``, exact matches first, then newest.

        With ``may_read``, only those it allows; the source is asked nothing about the rest.

        Raises:
            FlowRefusedError: Too busy, or no answer.
        """
        config = self.database(database)
        dialect = DIALECT_OF.get(config.type.lower())
        kept = await asyncio.to_thread(self.kept)
        if may_read is not None:
            here = [stored for stored in kept if stored.flow.dialect == dialect]
            kept = [stored for stored in here if await self._allowed(stored, may_read)]
        if dialect is None or not kept:
            return []
        async with self._turn(self.looks), self._opened(config) as gateway:
            found = await self._in_time(
                reusable_here(kept, self.statements, self.profiler_for(gateway, config), dialect)
            )
        excluded = self.settings.settings.excluded_tables
        return [
            one
            for one in found
            if set(one.stored.flow.tables)
            == set(select_tables(one.stored.flow.tables, config.included_tables, excluded))
        ]

    async def _allowed(self, stored: StoredFlow, may_read: MayRead) -> bool:
        """Whether ``may_read`` allows it. Not when what it reads cannot be told."""
        try:
            return may_read((await self._written(stored)).touched)
        except FlowMisfitError:
            return False

    async def _written(self, stored: StoredFlow, by: View = "stage") -> CompiledFlow:
        try:
            return await self.statements.of(stored.flow, by)
        except FlowSqlError:
            raise FlowMisfitError(
                f"The SQL of the flow '{stored.flow.name}' cannot be written by this version: "
                "it has to be looked at and certified again"
            ) from None

    async def _kept_for(self, name: str, may_read: MayRead | None) -> StoredFlow:
        """The certified flow called ``name``, judged as it is kept now: what is read after
        this is this definition, whatever is certified under the name meanwhile."""
        stored = await asyncio.to_thread(self.kept_as, name)
        if may_read is not None and not may_read((await self._written(stored)).touched):
            raise FlowWithheldError(
                f"The flow '{stored.flow.name}' reads what is masked for this caller"
            )
        return stored

    async def look(self, name: str, database: str, may_read: MayRead | None = None) -> Reusable:
        """The certified flow called ``name``, and how it fits ``database``.

        A stage or a place its file has no position for is given one among the others, by the
        definition's order alone: the data's moves are asked for when it is certified.

        Raises:
            FlowRefusedError: There is none, its file was changed, ``may_read`` does not
                allow it, or it does not fit; or too busy, or no answer.
        """
        stored = await self._kept_for(name, may_read)
        config = self._for(stored.flow, database)
        async with self._turn(self.looks), self._opened(config) as gateway:
            found = await self._fit(stored, config, gateway)
        return _shown(stored, found.match)

    async def redraw(
        self,
        name: str,
        database: str,
        positions: Mapping[str, Position],
        place_positions: Mapping[str, Position],
        may_read: MayRead | None = None,
    ) -> Reusable:
        """Save where stages and places of the certified flow called ``name`` are drawn; what
        :meth:`look` then gives.

        Those not said stay where they are, which is judged as a look shows it: a position
        that is said may lie over none, and what lay over another before is let be. Judged
        twice: before the database is asked, and again by the store while it holds what is
        saved, since somebody else may have saved in between.
        The certification, the digest and every figure are what they were.

        Raises:
            FlowRefusedError: As :meth:`look`; or a position is none the flow can be drawn
                by, or it cannot be saved.
        """

        def judge(flow: Flow) -> None:
            _refuse_undrawable(_placed(flow, None, []), positions, place_positions)

        def save(stored: StoredFlow) -> StoredFlow:
            now = datetime.now(UTC)
            return self.store.redraw(stored.name, positions, place_positions, now, judge)

        return await self._drawn_anew(name, database, may_read, judge, save)

    async def drawn_as_certified(
        self, name: str, database: str, may_read: MayRead | None = None
    ) -> Reusable:
        """Forget what was saved of where the certified flow called ``name`` is drawn; what
        :meth:`look` then gives. The same when nothing was saved.

        Raises:
            FlowRefusedError: As :meth:`look`; or it cannot be removed.
        """

        def forget(stored: StoredFlow) -> StoredFlow:
            self.store.as_certified(stored.name)
            return self.store.get(stored.name)

        return await self._drawn_anew(name, database, may_read, lambda flow: None, forget)

    async def _drawn_anew(
        self,
        name: str,
        database: str,
        may_read: MayRead | None,
        judge: Callable[[Flow], None],
        change: Callable[[StoredFlow], StoredFlow],
    ) -> Reusable:
        """The one door to where a flow is drawn: a look's own, then ``judge``, then ``change``."""
        stored = await self._kept_for(name, may_read)
        config = self._for(stored.flow, database)
        judge(stored.flow)
        async with self._turn(self.looks):
            async with self._opened(config) as gateway:
                match = (await self._fit(stored, config, gateway)).match
            # The source is let go by now: nothing it does can fail what was saved.
            try:
                drawn = await asyncio.to_thread(change, stored)
            except FlowStoreError as error:
                now = await asyncio.to_thread(self.kept_as, name)
                if now.name != stored.name:
                    raise FlowReplacedError(
                        f"The flow '{name}' was certified anew meanwhile: look at it again"
                    ) from None
                raise FlowUnsavedError(
                    f"Where the flow '{name}' is drawn could not be changed: {error}"
                ) from None
        return _shown(drawn, match)

    async def _fit(
        self, stored: StoredFlow, config: DatabaseConfig, gateway: DatabaseGateway
    ) -> Reusable:
        await self._written(stored)
        here = await self._in_time(
            fingerprint_here(self.statements, self.profiler_for(gateway, config), stored.flow)
        )
        if here is None:
            raise FlowMisfitError(
                f"The database '{config.name}' is not one the flow '{stored.flow.name}' is for: a "
                "table or a column the flow reads is not in it, or its account may not see it"
            )
        match = stored.fingerprint.against(here)
        if match == "none":
            raise FlowMisfitError(
                f"The schema is not the one the flow '{stored.flow.name}' was certified on: a "
                "column it reads has changed its type. It has to be certified again"
            )
        return Reusable(stored, match)

    async def read(
        self,
        name: str,
        database: str,
        start: datetime,
        end: datetime,
        may_read: MayRead | None = None,
        by: View = "stage",
    ) -> FlowReading:
        """The figures of one window: what stands where at its end, and what moved in it.

        By the flow's stages or by the places they are gathered into; the share that came
        late is a stage's in both.

        Raises:
            FlowRefusedError: As :meth:`look`; or no window.
        """
        stored = await self._kept_for(name, may_read)
        _on_its_clock(start, end)
        if start >= end:
            raise FlowWindowError("A window's start has to come before its end")
        config = self._for(stored.flow, database)
        async with self._turn(self.slots), self._opened(config) as gateway:
            await self._fit(stored, config, gateway)
            compiled = await self._written(stored, by)
            ask = _Asking(compiled, gateway, start, end, self.query_seconds)
            least = self.settings.settings.flows.min_group
            figures = await self._asked(stored.flow, by, ask, least, config.name)
        return FlowReading(stored, figures, by)

    async def history(
        self,
        name: str,
        database: str,
        end: datetime | None = None,
        *,
        every: int | None = None,
        count: int = 8,
        may_read: MayRead | None = None,
        by: View = "stage",
        unit: Unit = "days",
    ) -> FlowHistory:
        """What counted and stood where at ``count`` moments, the last of them ``end`` and
        ``every`` days or calendar months (``unit``) between them, and what entered in the
        time before each. Without ``every``: 7 days, or 1 month.

        Each is what :meth:`read` gives of that window. Asked in one statement on every
        engine: there is no other way to ask for it, so one that comes to nothing is told as
        a source that did not answer. Without ``end`` the last is now: on the flow's clock, or
        by this server's where it says none.

        Raises:
            FlowRefusedError: As :meth:`read`; or the flow is of today's states.
        """
        stored = await self._kept_for(name, may_read)
        if every is None:
            every = _APART.get(unit, 1)
        windows = _windows(self._now(stored.flow) if end is None else end, count, every, unit)
        config = self._for(stored.flow, database)
        without = (await self._written(stored, by)).without
        if without:
            raise FlowPastlessError(f"The flow '{stored.flow.name}' has no history: {without}")
        least = self.settings.settings.flows.min_group
        async with self._turn(self.slots), self._opened(config) as gateway:
            await self._fit(stored, config, gateway)
            asked = await self.statements.history(stored.flow, count, by)
            rows = await _answer(gateway, asked.query, asked.bind(windows), self.query_seconds)
            moments = _past(stored.flow.stands_in(by), asked, rows, windows, least)
        return FlowHistory(stored, least, moments, by, every)

    async def _asked(
        self, flow: Flow, by: View, ask: _Asking, least: int, database: str
    ) -> FlowFigures:
        """The figures, in one statement where the flow's engine is asked so.

        When that comes to nothing, whatever the reason, they are asked one after another
        as everywhere else, once, and what those say is what is told. Where that was waited
        for (:meth:`_was_waited_for`) the one statement is then not tried again for a while
        (``FALL_BACK_FOR``), which nobody is told; a failure that came at once is not
        remembered, and the next read tries again.
        """
        asked = _one_statement(flow, by, database)
        if ask.compiled.reads_whole and not self._fell_back_lately(asked):
            since = self.clock()
            try:
                figures = await _figures(flow, by, await ask.at_once(), least)
                self.fell_back.pop(asked, None)
                return figures
            except Exception as error:
                # One that came at once leaves what a read beside this one remembered meanwhile.
                if self._was_waited_for(error, since):
                    self._remember(asked)
                # Its kind and no more: its words may hold SQL or a row's value.
                logger.warning(
                    "Flow figures: %s did not give a whole read in one statement (%s), "
                    "asked for each figure instead",
                    database,
                    type(error).__name__,
                )
        return await _figures(flow, by, ask, least)

    def _was_waited_for(self, error: Exception, since: datetime) -> bool:
        """Whether trying again would cost a wait: the patience ran out, however short it is,
        or the failure took its time, as a server's own limit does."""
        return isinstance(error, TimeoutError) or self.clock() - since >= FALL_BACK_WORTH

    def _fell_back_lately(self, asked: OneStatement) -> bool:
        since = self.fell_back.get(asked)
        # Not when it is ahead: a clock that was set back would make the time longer.
        return since is not None and timedelta(0) <= self.clock() - since < FALL_BACK_FOR

    def _remember(self, asked: OneStatement) -> None:
        self.fell_back.pop(asked, None)
        while len(self.fell_back) >= FALL_BACKS_KEPT:
            del self.fell_back[next(iter(self.fell_back))]
        self.fell_back[asked] = self.clock()

    @asynccontextmanager
    async def _turn(self, places: asyncio.Semaphore) -> AsyncIterator[None]:
        """One of the few ``places`` to read from, waited for a while and always given back."""
        try:
            await asyncio.wait_for(places.acquire(), self.wait_seconds)
        except TimeoutError:
            raise FlowBusyError("Other reads of flows are running: ask again in a moment") from None
        try:
            yield
        finally:
            places.release()


@contextmanager
def _naming(database: str) -> Iterator[None]:
    """Turn what a source fails with into its kind: its words may hold SQL or a row's value."""
    try:
        yield
    except (FlowRefusedError, FlowError, FlowSqlError, FlowStoreError):
        raise
    except Exception as error:
        kind = type(error).__name__
        logger.warning("Flow figures: %s did not answer (%s)", database, kind)
        raise FlowSourceError(f"The database '{database}' did not answer ({kind})") from None


Row = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class _Asking:
    """The figures of one flow, asked of a source for one window: one after another, or at once."""

    compiled: CompiledFlow
    gateway: DatabaseGateway
    start: datetime
    end: datetime
    seconds: float
    #: The rows of each figure, once they were asked for in one statement.
    given: Mapping[tuple[Any, str | None], list[Row]] | None = None

    async def at_once(self) -> _Asking:
        """The same, with every figure already answered by the one statement of them all."""
        whole = self.compiled.whole
        if whole is None:
            raise FlowSqlError("the flow has no statement of a whole read")
        return replace(self, given=whole.apart(await self._answer(whole.query)))

    async def rows(self, figure: Any, of: str | None = None) -> list[Row]:
        if self.given is not None:
            return self.given[figure, of]
        return await self._answer(self.compiled.query(figure, of))

    async def _answer(self, query: FlowQuery) -> list[Row]:
        moments = {"at": self.end, "from": self.start, "to": self.end}
        values = query.bind({name: moments[name] for name in query.moments})
        return await _answer(self.gateway, query, values, self.seconds)

    async def number(self, figure: Any, column: str, of: str | None = None) -> int:
        (row,) = await self.rows(figure, of)
        return int(row[column])

    async def by_stage(self, figure: Any) -> dict[str, int]:
        return _by_stage(await self.rows(figure))

    async def by_move(self, figure: Any, column: str = "objects") -> dict[Move, Decimal]:
        return {
            (row["from_stage"], row["to_stage"]): Decimal(str(row[column]))
            for row in await self.rows(figure)
        }


async def _answer(
    gateway: DatabaseGateway, query: FlowQuery, values: dict[str, Any], seconds: float
) -> list[Row]:
    rows = await in_time(gateway.execute_query(query.sql, values), seconds)
    # Oracle and others hand column names back in their own case.
    return [{str(name).lower(): value for name, value in row.items()} for row in rows]


def _by_stage(rows: Iterable[Row]) -> dict[str, int]:
    return {row["stage"]: int(row["objects"]) for row in rows}


def _counts(names: Iterable[str], found: Mapping[str, int], least: int) -> dict[str, Given]:
    """A count for each of ``names``. A stage with nothing in it has no row."""
    return {name: given_count(found.get(name, 0), least) for name in names}


async def _keeps_dates(profiler: TableProfiler, flow: Flow) -> None:
    """Refuse a flow that says a clock and reads a moment from a column that is no date to its
    database: a day written as text cannot be told from a time, and would be turned like one."""
    present = await profiler.tables()
    for table, column in flow.dates:
        if table not in present:
            continue  # said by what holds the definition to the schema
        kinds = {one.name: one.kind for one in (await profiler.outline(table)).columns}
        if kinds.get(column, "date") not in ("date", "datetime"):
            raise FlowMisfitError(
                f"clock: {quoted(f'{table}.{column}')} is {kinds[column]} to the database, and "
                "only a date's clock can be told"
            )


def _on_its_clock(*moments: datetime) -> None:
    if any(moment.tzinfo is not None for moment in moments):
        raise FlowWindowError(
            "A window is on the clock the flow says, or the database's own where it says none: "
            "write its moments without an offset"
        )


def _windows(end: datetime, count: int, every: int, unit: Unit) -> list[tuple[datetime, datetime]]:
    """``count`` windows of ``every`` days or months one after another, the last up to ``end``."""
    _on_its_clock(end)
    if unit not in _MOST_APART:
        raise FlowWindowError("The moments of a history are days or months apart")
    if not (1 <= every <= _MOST_APART[unit] and 1 <= count <= MOST_MOMENTS):
        raise FlowWindowError(
            f"A history is of 1 to {MOST_MOMENTS} moments, 1 to {MOST_DAYS_APART} days "
            f"or 1 to {MOST_MONTHS_APART} months apart"
        )
    try:
        return windows_back(end, count, every, unit)
    except OverflowError:
        raise FlowWindowError("A history cannot begin before the year 1") from None


def _past(
    names: Sequence[str],
    asked: HistoryRead,
    rows: Iterable[Row],
    windows: Sequence[tuple[datetime, datetime]],
    least: int,
) -> tuple[PastMoment, ...]:
    """The moments of a history, each figure given or held back by what it is about."""
    return tuple(
        PastMoment(
            start,
            end,
            # No row where nothing counted yet.
            counted=given_count(sum(int(row["objects"]) for row in found["counted"]), least),
            stock=_counts(names, _by_stage(found["stock"]), least),
            inflow=_counts(names, _by_stage(found["inflow"]), least),
        )
        for (start, end), found in zip(windows, asked.apart(rows), strict=True)
    )


async def _figures(flow: Flow, by: View, ask: _Asking, least: int) -> FlowFigures:
    """Every figure ``flow`` has, each given or held back by what it is about.

    A place's is judged by its own number, whatever its stages' would be.
    """
    names = flow.stands_in(by)

    def count(number: int | Decimal) -> Given:
        return given_count(number, least)

    def counts(found: Mapping[str, int]) -> dict[str, Given]:
        return _counts(names, found, least)

    counted = count(await ask.number("counted", "objects"))
    stock = counts(await ask.by_stage("stock"))
    if ("transitions", None) not in ask.compiled.queries:
        return FlowFigures(least, counted, stock, without=ask.compiled.without)
    inflow = counts(await ask.by_stage("inflow"))
    outflow = counts(await ask.by_stage("outflow"))
    made = await ask.by_move("transitions")
    moves = in_order(names, made)
    days = await ask.by_move("days", "days")
    amounts: dict[str, dict[str, Given]] = {}
    undated: dict[str, Given] = {}
    waiting: dict[str, Given] = {}
    for measure, one in flow.measures.items():
        parts = {row["stage"]: row for row in await ask.rows("amount", measure)}
        amounts[measure] = {
            name: given(Decimal(str(parts[name]["amount"])), int(parts[name]["objects"]), least)
            if name in parts
            else Given(Decimal(0))
            for name in names
        }
        if by == "stage":
            waiting[measure] = _together((parts.get(name) for name in flow.before_goal), least)
        if one.at:
            undated[measure] = count(await ask.number("undated", "documents", measure))
    late: dict[str, LateGiven] = {}
    for rule in flow.late:
        (row,) = await ask.rows("late", rule.stage)
        judged, share = int(row["judged"]), row["late_share"]
        late[rule.stage] = LateGiven(
            share=given(None if share is None else Decimal(str(share)), judged, least),
            judged=count(judged),
            undated=count(int(row["undated"])),
        )
    goal = None
    if flow.goal is not None and by == "stage":
        goal = GoalGiven(flow.goal, inflow[flow.goal], waiting)
    return FlowFigures(
        least=least,
        counted=counted,
        stock=stock,
        inflow=inflow,
        outflow=outflow,
        transitions={move: count(made[move]) for move in moves},
        days={move: given(days.get(move), int(made[move]), least) for move in moves},
        amounts=amounts,
        undated=undated,
        late=late,
        goal=goal,
    )


def _one_statement(flow: Flow, by: View, database: str) -> OneStatement:
    """What a whole read asks of whom. A flow that says no place has one view, as its
    statements have."""
    return database, flow.definition, by if flow.says_places else "stage"


def _together(parts: Iterable[Row | None], least: int) -> Given:
    """The amounts of several stages as one figure, about the objects behind them all: an
    object stands in one stage at a time. A stage with nothing in it has no row."""
    found = [row for row in parts if row is not None]
    amount = sum((Decimal(str(row["amount"])) for row in found), Decimal(0))
    return given(amount, sum(int(row["objects"]) for row in found), least)


def _said_places(flow: Flow) -> list[tuple[str, tuple[str, ...]]]:
    """The places it says, in their order; none where every stage is only its own."""
    return list(flow.places.items()) if flow.says_places else []


def _refuse_out_of_reach(flow: Flow) -> None:
    """Refuse a position a definition says that nothing can be drawn at: it is held to what
    one saved by hand is."""
    layout = flow.layout
    parts = {"positions": layout.positions, "place_positions": layout.place_positions}
    for part, positions in parts.items():
        for name, position in positions.items():
            if not within_reach(position):
                called = name if name in flow.drawn else quoted(name)
                raise FlowRefusedError(f"layout.{part}.{called}: not a position, which is {_REACH}")


def _refuse_undrawable(
    flow: Flow, positions: Mapping[str, Position], place_positions: Mapping[str, Position]
) -> None:
    """Refuse positions that ``flow``, with a position for all it has, cannot be drawn by."""
    if not positions and not place_positions:
        raise FlowDrawingError("Nothing is said of where the flow is drawn")
    if place_positions and not flow.says_places:
        raise FlowDrawingError("The flow says no place, so it has none to be drawn")
    layout = flow.layout
    _refuse_over("stage", positions, layout.positions)
    _refuse_over("place", place_positions, layout.place_positions)


def _refuse_over(
    kind: str, said: Mapping[str, Position], there_are: Mapping[str, Position]
) -> None:
    if len(said) > len(there_are):
        raise FlowDrawingError(f"There are more {kind}s said than the flow has")
    for name, position in said.items():
        if name not in there_are:
            raise FlowDrawingError(f"{quoted(name)} is no {kind} of the flow")
        if not within_reach(position):
            raise FlowDrawingError(f"The position of {quoted(name)} is not {_REACH}")
    drawn = {**there_are, **said}
    for name in said:
        for other, at in drawn.items():
            if other != name and overlap(drawn[name], at):
                raise FlowDrawingError(
                    f"{quoted(name)} would lie over {quoted(other)}: a {kind} takes a cell "
                    f"{LAYER:.0f} wide and {LANE:.0f} high"
                )


def _shown(stored: StoredFlow, match: Match) -> Reusable:
    """What a look gives of ``stored``: a stage or a place without a position is given one."""
    return Reusable(replace(stored, flow=_placed(stored.flow, None, [])), match)


def _placed(flow: Flow, before: Flow | None, moves: list[Move]) -> Flow:
    """``flow`` with a position for every stage, and for every place when it says any,
    moving none that has one; and with the pictograms it has, or had. What is said of a name
    the flow does not have is left out."""
    had, says = before.layout if before else Layout(), flow.layout
    icons = {**had.icons, **says.icons}
    layout = Layout(
        positions=_positions({**had.positions, **says.positions}, flow.stands_in("stage"), moves),
        place_positions=_positions(
            {**had.place_positions, **says.place_positions},
            flow.stands_in("place"),
            _between_places(flow, moves),
        )
        if flow.says_places
        else {},
        icons={name: icons[name] for name in flow.drawn if name in icons},
    )
    return flow.model_copy(update={"layout": layout})


def _positions(
    known: Mapping[str, Position], names: Sequence[str], moves: list[Move]
) -> dict[str, Position]:
    """Afresh when none of ``names`` has a position, else a free one for each that has none."""
    if any(name in known for name in names):
        return placed(known, names, moves)
    return laid_out(names, moves)


def _between_places(flow: Flow, moves: list[Move]) -> list[Move]:
    """The stages' ``moves`` as moves of the places they are in; one inside a place is none."""
    place_of = {stage: place for place, stages in flow.places.items() for stage in stages}
    made = [(place_of[start], place_of[end]) for start, end in moves]
    return [(start, end) for start, end in made if start != end]
