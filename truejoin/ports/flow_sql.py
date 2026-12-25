"""Port: the SELECTs a flow's figures are read with, in its source database's own SQL.

A flow says where the objects of one database stand; its figures are worked
out where the rows are, each by one aggregate SELECT that returns a row for
each stage or move and no row of the database's own, or all of them by one that
returns the same rows one under another. The compiler is also
where a flow's expressions, written outside this process, are held to what a
flow may say.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol

from truejoin.domain.flows.checks import Check
from truejoin.domain.flows.flow import Flow, View
from truejoin.ports.dataset_sql import TableFacts

#: What can be asked of a flow, and the columns each answer has:
#:
#: - ``counted``: the objects that count by a moment (``objects``);
#: - ``stock``: how many stand in each stage at a moment (``stage``, ``objects``);
#: - ``inflow``, ``outflow``: how many entered and left each stage in a window
#:   (``stage``, ``objects``);
#: - ``transitions``: how many went from one stage to the next in a window
#:   (``from_stage``, ``to_stage``, ``objects``);
#: - ``amount``: one of the flow's measures over the objects standing in each
#:   stage at a moment, and how many of them have a part in it (``stage``,
#:   ``amount``, ``objects``). A document of another object counts when it is
#:   dated before that moment, and is divided among the followed objects it
#:   reaches; a part that leads to none is nobody's;
#: - ``undated``: how many documents of such a measure reach a followed object
#:   and have no date, and so are in no ``amount`` (``documents``);
#: - ``days``: the median days between entering one stage and the next, over
#:   the moves made in a window (``from_stage``, ``to_stage``, ``days``);
#: - ``late``: of the entries into one stage in a window, the share that came
#:   after its date, how many had a date to be held against, and how many had
#:   none and are in neither (``late_share``, with no value where none was
#:   judged; ``judged``; ``undated``).
#:
#: A stage or a move with nothing in it may have no row.
#:
#: In the place view the same figures are of the flow's places, under the same columns:
#: ``stage`` holds a place, and a move is between two of them. ``late`` is of a stage there too.
Figure = Literal[
    "counted", "stock", "inflow", "outflow", "transitions", "amount", "undated", "days", "late"
]  # fmt: skip


#: The figures a history has: ``counted`` and ``stock`` at each of its moments, and ``inflow``
#: in each of the windows that end at them.
PastFigure = Literal["counted", "stock", "inflow"]


class FlowSqlError(ValueError):
    """A flow whose SQL cannot be written, or a figure it does not have."""


@dataclass(frozen=True, slots=True)
class FlowQuery:
    """One aggregate SELECT, its values left as ``:name`` placeholders."""

    sql: str
    columns: tuple[str, ...]
    #: The moments the caller gives: ``at``; or ``from`` (in) and ``to`` (out); or none.
    moments: tuple[str, ...] = ()
    #: What the definition compares the data with, bound beside the moments.
    values: Mapping[str, str] = field(default_factory=dict)
    #: The numbers the caller gives beside its moments, which only a check takes: ``least``
    #: (a group smaller than that is small) or ``minutes`` (from the database's clock).
    numbers: tuple[str, ...] = ()

    @property
    def takes(self) -> tuple[str, ...]:
        """The name of everything the caller gives."""
        return (*self.moments, *self.numbers)

    def bind(self, moments: Mapping[str, datetime | int] | None = None) -> dict[str, Any]:
        """Every value the statement names, to run it with.

        Raises:
            FlowSqlError: When ``moments`` (and numbers) are not the ones it takes.
        """
        given = moments or {}
        if set(given) != set(self.takes):
            wanted = ", ".join(self.takes) or "no moment"
            raise FlowSqlError(f"it takes {wanted}, not {', '.join(given) or 'none'}")
        return {**self.values, **given}


@dataclass(frozen=True, slots=True)
class WholeRead:
    """Every figure of a flow in one SELECT, which takes the moments of them all.

    A row says which figure it is of (``figure``) and of which measure or stage
    (``of_which``, nothing where it is of the whole flow), and holds that figure's columns;
    in the others it has nothing.
    """

    query: FlowQuery
    #: Each figure's columns, and what the statement calls them.
    figures: Mapping[tuple[Figure, str | None], Mapping[str, str]]

    def apart(
        self, rows: Iterable[Mapping[str, Any]]
    ) -> dict[tuple[Figure, str | None], list[Mapping[str, Any]]]:
        """The rows of each figure, as its own statement would give them.

        Raises:
            KeyError: When a row is of no figure of this read.
        """
        found: dict[tuple[Figure, str | None], list[Mapping[str, Any]]] = {
            figure: [] for figure in self.figures
        }
        for row in rows:
            figure = row["figure"], row["of_which"]
            own = self.figures[figure]
            found[figure].append({column: row[name] for column, name in own.items()})
        return found


@dataclass(frozen=True, slots=True)
class HistoryRead:
    """The figures of several moments in one SELECT, which takes a window for each.

    A row says which figure it is of (``figure``) and of which moment (``moment``, the place
    of its window among those given, from 0), and holds ``stage`` and ``objects``. ``stage``
    is a place in the place view, and nothing where the figure is of the whole flow. What
    there is none of has no row, ``counted`` neither.
    """

    query: FlowQuery
    #: How many moments it is of.
    count: int

    def bind(self, windows: Sequence[tuple[datetime, datetime]]) -> dict[str, Any]:
        """Every value the statement names, for ``windows``: each its start and its end, which
        is the moment.

        Raises:
            FlowSqlError: When there are not as many as it is of.
        """
        if len(windows) != self.count:
            raise FlowSqlError(f"it takes {self.count} windows, not {len(windows)}")
        ends = (moment for window in windows for moment in window)
        return self.query.bind(dict(zip(self.query.moments, ends, strict=True)))

    def apart(
        self, rows: Iterable[Mapping[str, Any]]
    ) -> list[dict[PastFigure, list[Mapping[str, Any]]]]:
        """The rows of each figure, by moment in the order the windows were given in.

        Raises:
            KeyError: When a row is of no figure or no moment of this read.
        """
        found: dict[int, dict[PastFigure, list[Mapping[str, Any]]]] = {
            number: {"counted": [], "stock": [], "inflow": []} for number in range(self.count)
        }
        for row in rows:
            found[int(row["moment"])][row["figure"]].append(row)
        return list(found.values())


@dataclass(frozen=True, slots=True)
class CompiledFlow:
    """A flow's figures as SELECTs, by figure and by what it is of.

    ``amount`` and ``undated`` are of a measure and ``late`` of a stage; the
    others are of the whole flow (``None``).
    """

    queries: Mapping[tuple[Figure, str | None], FlowQuery]
    #: Why the figures it does not have cannot be had, where there is a reason.
    without: str = ""
    #: Every column the definition names, by table: what it needs a database to have.
    touched: Mapping[str, frozenset[str]] = field(default_factory=dict)
    #: The same figures in one statement, and whether the flow's engine is to be asked so.
    whole: WholeRead | None = None
    reads_whole: bool = False

    def query(self, figure: Figure, of: str | None = None) -> FlowQuery:
        """The SELECT of ``figure``.

        Raises:
            FlowSqlError: When the flow has no such figure, with the reason.
        """
        found = self.queries.get((figure, of))
        if found is None:
            asked = figure if of is None else f"{figure} of '{of}'"
            reason = self.without or "the definition has none"
            raise FlowSqlError(f"{asked}: {reason}")
        return found


class FlowSqlCompiler(Protocol):
    def compile(
        self,
        flow: Flow,
        schema: Mapping[str, TableFacts] | None = None,
        by: View = "stage",
    ) -> CompiledFlow:
        """Write the figures of ``flow`` as SELECTs in its own dialect, in one view: each by
        itself, and all of them in one.

        Of a flow that says no place the two views are the same statements. What a flow
        touches is the same in both.

        With ``schema`` (table name to facts), every table and column the
        flow names must be in it.

        Raises:
            FlowSqlError: For an expression that is more than a scalar over
                its own table, a name the schema lacks, or a table called as a
                step of the statements is, in either view.
        """
        ...

    def history(self, flow: Flow, count: int, by: View = "stage") -> HistoryRead:
        """Write what stood in each stage, or place, of ``flow`` at ``count`` moments and what
        entered it in the window before each, as one SELECT.

        Raises:
            FlowSqlError: As :meth:`compile`; for a flow of today's states, which has no
                history; and for no moment.
        """
        ...


@dataclass(frozen=True, slots=True)
class CompiledChecks:
    """What a flow's definition is checked with: aggregate SELECTs, by check and subject.

    ``nobodys`` and ``units`` are of a measure, and ``undated`` of a place in
    the definition (``late.<stage>``, ``measures.<name>``); the others are of
    the whole flow (``None``), with a row for each thing they are about:

    - ``has_objects``: for each stage ever entered, how many entries it had, beside how
      many objects count (``objects``, ``stage``, ``entries``). One row with no
      ``stage`` when none was;
    - ``stages_cover``: the objects that count and stand in no stage
      (``in_no_stage``), and for a flow of today's states in several (``in_several``);
    - ``order_holds``: for each dated stage, its entries, and those a further one was
      entered before, by the day where either keeps only that (``stage``, ``entries``,
      ``dropped``). Dropped they are unless the flow's rules keep them, and counted here
      either way;
    - ``link_fans``: for each link and the object it is left from, the most records one
      record leads to (``link``, ``left_from``, ``most``);
    - ``lines_name_one``: for each link whose lines name the records it is walked to by
      other than their key, and the object they are of, the most records that count one
      line names (``link``, ``named``, ``most``);
    - ``routes_reach``: for each other object, its documents that count, those that leave
      by no route, and those that leave and reach no object that counts (``name``,
      ``documents``, ``no_route``, ``not_counting``);
    - ``log_orphans``: for each log, its rows and those whose object is gone
      (``name``, ``entries``, ``gone``);
    - ``nobodys``: what of a measure's documents is given to no followed object, and what
      they are worth, both in size whatever the sign (``nobodys``, ``whole``);
    - ``excluded``: for each condition of each object, by its place in the list, the rows
      it leaves out of all its table's (``name``, ``place``, ``rows_out``, ``rows_all``);
    - ``unclaimed``: for each table, by the first object that reads it, the rows that are
      no object's (``name``, ``rows_out``, ``rows_all``);
    - ``undated``: the entries or documents with no date, of all (``undated``, ``looked_at``);
    - ``units``: how many units a measure has (``units``);
    - ``small_groups``: the stages somebody stands in at ``at``, fewer than ``least`` of
      them (``stage``); how many is not said;
    - ``clock_shift``: the entries on another day ``minutes`` from the database's clock,
      of all (``shifted``, ``entries``).

    A check the definition gives nothing to ask about is not here.
    """

    queries: Mapping[tuple[Check, str | None], FlowQuery]


class FlowCheckCompiler(Protocol):
    def compile(self, flow: Flow, schema: Mapping[str, TableFacts] | None = None) -> CompiledChecks:
        """Write what ``flow`` is checked with, in its own dialect.

        Held to the same rules as its figures, and refused for the same reasons.

        Raises:
            FlowSqlError: As :meth:`FlowSqlCompiler.compile`.
        """
        ...
