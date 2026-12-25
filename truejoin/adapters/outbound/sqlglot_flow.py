"""A flow's figures written as aggregate SELECTs of its source database's dialect.

Every figure is read from the same few steps, each a common table expression. Here and in
this module's texts a step goes by its short name; in a statement it is ``tj_`` and that name
(:func:`as_written`), so that it stands in front of no table a database is likely to have:

- ``dated``: for each document that counts, on each of its routes, the followed
  object it reaches and the moment it gives. A document carries the object only
  when every object on the route counts, so each one's conditions are in the join.
- ``firsts``: a dated stage is entered once, with the first of those.
- ``kept``: a date only moves an object forward. An entry is dropped when a
  dated stage further on was entered before it: on an earlier day, or at an
  earlier time of the same day. A moment at exactly midnight says the day and not
  the time, so it comes before nothing of its own day.
- ``logged``: a stage read from a log is entered at every row that says so, and
  none of those is dropped.
- ``still_in``, ``stands_at``: what is left of both, and where each stands. A time
  stands at itself. A day stands right after the last time in it of a stage earlier
  in the definition, or at its start: at that moment, and what the column said is
  kept beside it (``written``), which is what an entry is late by.
- ``in_turn``, ``entries``, ``visits``: in order of time, and of the definition on equal
  moments, that is the object's way. An entry into the stage it already stands in is
  none. It leaves a stage when it enters the next.

In the place view the stages are gathered into the definition's places, by one step more.
What was ``entries`` is ``stage_entries``, and an object's entries into places are read from it:

- ``in_place``: each entry with the place its stage is in. It keeps the stage's own ``step``,
  so entries of one moment stay in the stages' order wherever a place's stages stand.
- ``place_turns``, ``entries``: of entries that follow one another in one place the first.
  A place is entered once, and again when the object has been elsewhere.

``visits`` and what follows are read from those as from the stages'. How late an entry is
stays a stage's figure: its statement is the stage view's own.

A measure of another object than the followed one is read from its documents:

- ``documents``: each document, on each way it reaches a followed object, with the
  part of its measure that goes that way. Each step gives the next record the weight
  of the lines to it over the weight of all the lines of the record being left; a
  record that leaves by several links, where its routes part, is first divided
  evenly among those. Parts multiply along the way and add up over its lines. What
  leads to a record that does not count is in no row, and so is nobody's.
- ``dates``: the moment each document counts from.
- ``totals``: what each followed object has by the moment asked about.

A definition's own rules (``domain/flows/rules.py``) each write one of these steps another
way: ``firsts`` takes the last date (``entry``), ``kept`` drops nothing (``backdated``),
``moves`` keeps the day of each moment (``days``), ``deadlines`` stands between the dates an
entry is late by and the earliest of them (``due_day``, ``grace_days``), and the lines of
``documents`` weigh the same for each record they lead to (``shared``). With none, each
statement is letter for letter what it was before there were any, but for the ``tj_``.

The rules were tried on two worlds worked out by hand before this was written
(docs/plans/flows/ANALIZ.md 5.4 and 5.11, and spike/measures, spike/decisions,
spike/sameday and spike/tuning beside it).

A flow's expressions are held to the dataset compiler's allow list, and by its
checker: a column stands bare in them, and here gets the alias of its table.
Moments, and the log values a stage is read from, are placeholders the gateway
binds. The names in these statements are of three kinds: what the database
reports is quoted, what an expression's author wrote keeps its quoting, and the
steps and their columns are this module's own words, none of them reserved.

Beside a statement for each figure there is one that gives them all (:meth:`FlowWriter.whole`):
the same steps, each once, and the same last SELECTs one under another. It is put together
from the trees the others are written from, and held to what they are.

A history (:meth:`FlowWriter.history`) is one statement as well: the steps up to ``visits``,
and one more, ``moments``, a row for each moment asked about with the window that ends at it.
Its last SELECTs are those of the stock, of what counts and of the inflow, joined to it.

Each finished statement is read back once, with its values bound as the gateway
binds them, and reads the definition's own tables or is not handed out.

What a definition is checked with is written from the same steps, beside this in
``sqlglot_flow_checks.py``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import count

import sqlglot
from sqlglot import exp

from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_dataset import (
    ExpressionChecker,
    bare_alias,
    quoted,
    reads_only,
    table_as,
)
from truejoin.domain.flows.flow import (
    Condition,
    Flow,
    FlowError,
    FlowMeasure,
    Late,
    Link,
    Stage,
    View,
)
from truejoin.domain.flows.rules import RulesError, said_rules
from truejoin.ports.dataset_sql import DatasetSqlError, TableFacts
from truejoin.ports.flow_sql import (
    CompiledFlow,
    Figure,
    FlowQuery,
    FlowSqlError,
    HistoryRead,
    PastFigure,
    WholeRead,
)

#: A moment with its time of day, to the fraction the engine keeps.
_MOMENT = {
    "postgres": "TIMESTAMP",
    "mysql": "DATETIME(6)",
    "tsql": "DATETIME2",
    "oracle": "TIMESTAMP",
}

#: A column's moment on the clock of a flow that says one, by what the column is: with a time
#: zone it knows its moment, a day is nobody's to turn, and the rest was written by the clock
#: the definition says. The database says what it is, at each read: the definition cannot be
#: wrong about it, and a column that is changed is not read by what it was.
_ON_ITS_CLOCK = {
    "postgres": "CASE CAST(PG_TYPEOF({column}) AS TEXT) "
    "WHEN 'timestamp with time zone' "
    "THEN CAST({column} AS TIMESTAMPTZ) AT TIME ZONE CAST({day} AS TEXT) "
    "WHEN 'date' THEN CAST({column} AS TIMESTAMP) "
    "ELSE CAST({column} AS TIMESTAMP) AT TIME ZONE CAST({columns} AS TEXT) "
    "AT TIME ZONE CAST({day} AS TEXT) END",
}
#: What the two zones are bound as.
_CLOCK_DAY, _CLOCK_COLUMNS = "clock_day", "clock_columns"

#: The day a moment is on, as a moment: its midnight. What is equal to it keeps only the day.
#: A DATE of Oracle's keeps the time of day, and its TRUNC(d, 'DAY') is the first of the week.
_DAY = {
    "postgres": "CAST(CAST({moment} AS DATE) AS TIMESTAMP)",
    "mysql": "CAST(CAST({moment} AS DATE) AS DATETIME(6))",
    "tsql": "CAST(CAST({moment} AS DATE) AS DATETIME2)",
    "oracle": "CAST(TRUNC({moment}) AS TIMESTAMP)",
}

#: The last moment of the day ``due`` begins: a day later, less the least the engine's type
#: keeps (a tenth of a microsecond in a DATETIME2). In one step, and never past that day: the
#: day after 9999-12-31, which some write for "no date", is more than an engine can say.
_END_OF_DAY = {
    "postgres": "due + INTERVAL '23:59:59.999999'",
    "mysql": "due + INTERVAL 86399999999 MICROSECOND",
    "tsql": "DATEADD(NANOSECOND, 999999900, DATEADD(SECOND, 86399, due))",
    "oracle": "due + NUMTODSINTERVAL(86399.999999, 'SECOND')",
}

#: ``moment`` some whole days later; one of the year 9999 as it is, for the same reason.
_LATER = {
    "postgres": "CASE WHEN EXTRACT(YEAR FROM due) < 9999 "
    "THEN {moment} + INTERVAL '{days} DAYS' ELSE {moment} END",
    "mysql": "CASE WHEN YEAR(due) < 9999 THEN {moment} + INTERVAL {days} DAY ELSE {moment} END",
    "tsql": "CASE WHEN YEAR(due) < 9999 THEN DATEADD(DAY, {days}, {moment}) ELSE {moment} END",
    "oracle": "CASE WHEN EXTRACT(YEAR FROM due) < 9999 "
    "THEN {moment} + NUMTODSINTERVAL({days}, 'DAY') ELSE {moment} END",
}

#: What a line's weight is divided as: a number with a fraction, whatever the column is,
#: since a division of decimals keeps four digits on one engine and six on another.
_WEIGHT = {
    "postgres": "DOUBLE PRECISION",
    "mysql": "DOUBLE",
    "tsql": "FLOAT",
    "oracle": "DOUBLE PRECISION",
}

#: The median days of each of ``moves``: the steps before the last, and the last. Days are
#: elapsed time, so half a day is 0.5 on every engine.
_DAYS: dict[str, tuple[tuple[tuple[str, str], ...], str]] = {
    "postgres": (
        (),
        "SELECT stage, next_stage, PERCENTILE_CONT(0.5) WITHIN GROUP "
        "(ORDER BY EXTRACT(EPOCH FROM left_at - entered) / 86400) "
        "FROM moves GROUP BY stage, next_stage",
    ),
    # MySQL has no percentile: the middle row, or the two in the middle. Divided last,
    # because its division keeps four more decimals than what it divides and no more.
    "mysql": (
        (
            (
                "timed",
                "SELECT stage, next_stage, TIMESTAMPDIFF(SECOND, entered, left_at) AS secs "
                "FROM moves",
            ),
            (
                "placed",
                "SELECT stage, next_stage, secs, "
                "ROW_NUMBER() OVER (PARTITION BY stage, next_stage ORDER BY secs) AS place, "
                "COUNT(*) OVER (PARTITION BY stage, next_stage) AS n FROM timed",
            ),
        ),
        "SELECT stage, next_stage, AVG(secs) / 86400 FROM placed "
        "WHERE place IN (FLOOR((n + 1) / 2), FLOOR((n + 2) / 2)) GROUP BY stage, next_stage",
    ),
    # SQL Server has the percentile as a window only, the same on every row of a move.
    "tsql": (
        (
            (
                "timed",
                "SELECT stage, next_stage, PERCENTILE_CONT(0.5) WITHIN GROUP "
                "(ORDER BY DATEDIFF_BIG(SECOND, entered, left_at) / 86400.0) "
                "OVER (PARTITION BY stage, next_stage) AS days FROM moves",
            ),
        ),
        "SELECT stage, next_stage, MAX(days) FROM timed GROUP BY stage, next_stage",
    ),
    # Two dates of Oracle's differ by days and their fraction, two timestamps by an interval.
    "oracle": (
        (),
        "SELECT stage, next_stage, PERCENTILE_CONT(0.5) WITHIN GROUP "
        "(ORDER BY CAST(left_at AS DATE) - CAST(entered AS DATE)) "
        "FROM moves GROUP BY stage, next_stage",
    ),
}

#: The dialects whose engine is asked for a whole read in one statement. PostgreSQL works a
#: step that is read more than once out once, and there it was measured: a fifth of the time of
#: the statements apart (docs/plans/flows/spike/single). The others go on being asked a
#: statement a figure until each is measured: SQL Server works a step out again at every
#: reading, so there may be nothing to gain, and MySQL and Oracle were not tried.
READS_WHOLE = frozenset({"postgres"})

#: Of a whole read's columns, those that hold a name and those that hold a share, an amount or
#: days. The others hold a count.
_NAMES = frozenset({"figure", "of_which", "stage", "from_stage", "to_stage"})
_NUMBERS = frozenset({"amount", "days", "late_share"})

#: What stands in a column of a whole read that a row's figure has not: nothing, of the
#: column's own kind, because an engine takes the kind of a column from its first rows and
#: PostgreSQL takes a bare NULL there for text. Of numbers the narrowest there is, so that the
#: kind the figure itself has is the one that is kept.
_NOTHING = {
    "postgres": {"name": "TEXT", "count": "BIGINT", "number": "DECIMAL(1, 0)"},
    "mysql": {"name": "CHAR", "count": "SIGNED", "number": "DECIMAL(1, 0)"},
    "tsql": {"name": "VARCHAR(100)", "count": "BIGINT", "number": "DECIMAL(1, 0)"},
    "oracle": {"name": "VARCHAR2(100)", "count": "NUMBER", "number": "NUMBER(1, 0)"},
}

#: What the name of every step begins with in a statement. Said here and nowhere else.
_OURS = "tj_"


def as_written(step: str) -> str:
    """What the step this module calls ``step`` is called in a statement."""
    return f"{_OURS}{step}"


#: What a step of a flow's statements may be called, as it is written there, the checks' among
#: them (``sqlglot_flow_checks.py``). A step stands in front of a table of its name in every
#: step after it, so a flow reads no table called as one. A step that is not here is not written.
STEPS = frozenset(
    as_written(step)
    for step in (
        *("dated", "firsts", "kept", "logged", "still_in", "stands_at", "in_turn"),
        *("entries", "visits", "documents", "dates", "totals", "moves", "timed", "placed"),
        *("stage_entries", "in_place", "place_turns"),  # the place view's
        *("limits", "deadlines", "earliest"),
        "moments",  # a history's
        *("followed", "parted", "worth"),
    )
)

#: What a second step of one name has after it in a whole read: ``tj_documents_2``.
_ANOTHER = re.compile(r"_[0-9]+$")


def _is_step(name: str) -> bool:
    """Whether a step of some statement may be called ``name``: as in :data:`STEPS`, or numbered."""
    return _ANOTHER.sub("", name) in STEPS


#: In a reported name, what the gateway's binder (``db/params.py``) would take for a value.
_LIKE_A_VALUE = re.compile(r"'|(?<![\w:]):[A-Za-z_]")

_TODAY_ONLY = (
    "the flow is read from snapshots, which keep only today's state: how many objects "
    "count and stand in each stage now, and no moment one entered or left a stage"
)


class SqlglotFlowCompiler:
    """Implements :class:`truejoin.ports.flow_sql.FlowSqlCompiler`."""

    def compile(
        self,
        flow: Flow,
        schema: Mapping[str, TableFacts] | None = None,
        by: View = "stage",
    ) -> CompiledFlow:
        """Write the figures of ``flow`` as SELECTs in its own dialect, by stage or by place."""
        checked = CheckedFlow.of(flow, schema)
        writer = FlowWriter(flow, checked, by)
        today = all(stage.kind == "snapshots" for stage in flow.stages)
        asked = dict(writer.of_today() if today else writer.of_moves())
        return CompiledFlow(
            queries={figure: writer.apart(one) for figure, one in asked.items()},
            without=_TODAY_ONLY if today else "",
            touched=checked.touched,
            whole=writer.whole(asked),
            reads_whole=flow.dialect in READS_WHOLE,
        )

    def history(self, flow: Flow, count: int, by: View = "stage") -> HistoryRead:
        """Write the history of ``count`` moments, by stage or by place, as one SELECT."""
        if count < 1:
            raise FlowSqlError("history: it is of one moment or more")
        checked = CheckedFlow.of(flow, None)
        if all(stage.kind == "snapshots" for stage in flow.stages):
            raise FlowSqlError(f"history: {_TODAY_ONLY}")
        return FlowWriter(flow, checked, by).history(count)


@dataclass(frozen=True)
class CheckedFlow:
    """A flow's expressions, parsed and held to the allow list, by what they are of."""

    touched: dict[str, frozenset[str]]
    objects: dict[str, list[exp.Expr]] = field(default_factory=dict)
    logs: dict[str, list[exp.Expr]] = field(default_factory=dict)
    today: dict[str, exp.Expr] = field(default_factory=dict)
    measures: dict[str, exp.Expr] = field(default_factory=dict)
    units: dict[str, exp.Expr] = field(default_factory=dict)

    @classmethod
    def of(cls, flow: Flow, schema: Mapping[str, TableFacts] | None) -> CheckedFlow:
        """``flow``, held to what one may say.

        Raises:
            FlowSqlError: With the place of what it may not.
        """
        _refuse_steps(flow.tables)
        try:
            return cls._held(flow, schema)
        except DatasetSqlError as e:
            raise FlowSqlError(str(e)) from e

    @classmethod
    def _held(cls, flow: Flow, schema: Mapping[str, TableFacts] | None) -> CheckedFlow:
        check = ExpressionChecker(
            flow.dialect, {table: table for table in flow.tables}, schema, whose="a flow"
        )
        table_of = {name: one.table for name, one in flow.objects.items()}

        def conditions(counts: list[Condition], place: str, table: str) -> list[exp.Expr]:
            return [
                check.scalar(condition.expr, f"{place}.counts[{index}]", table)
                for index, condition in enumerate(counts)
            ]

        held = cls(touched={})
        for name, one in flow.objects.items():
            check.known(one.table, one.key, f"objects.{name}.key")
            held.objects[name] = conditions(one.counts, f"objects.{name}", one.table)
        for name, link in flow.links.items():
            place = f"links.{name}"
            for own, table, column, other in _pairs(link, table_of):
                check.known(own, column, place)
                check.known(table, other, place)
            if link.share is not None:
                check.known(table_of[link.from_], link.share, f"{place}.share")
            if link.through is not None and link.through.share is not None:
                check.known(link.through.table, link.through.share, f"{place}.share")
        for name, log in flow.logs.items():
            place = f"logs.{name}"
            for column in (log.at, log.old, log.new, *log.match):
                check.known(log.table, column, place)
            for column in log.match.values():
                check.known(table_of[log.of], column, place)
            held.logs[name] = conditions(log.counts, place, log.table)
        for stage in flow.stages:
            table, place = table_of[stage.object], f"stages.{stage.id}"
            if stage.at is not None:
                check.known(table, stage.at, f"{place}.at")
            if stage.where is not None:
                held.today[stage.id] = check.scalar(stage.where, f"{place}.where", table)
        for name, measure in flow.measures.items():
            table, place = table_of[measure.object], f"measures.{name}"
            held.measures[name] = check.scalar(measure.expr, f"{place}.expr", table)
            if measure.unit is not None:
                held.units[name] = check.scalar(measure.unit, f"{place}.unit", table)
            for date in measure.at:
                check.known(table_of[date.object], date.column, f"{place}.at")
        for late in flow.late:
            for date in late.after:
                check.known(table_of[date.object], date.column, f"late.{late.stage}")
        held.touched.update({table: frozenset(names) for table, names in check.touched.items()})
        return held


def _refuse_steps(tables: Iterable[str]) -> None:
    """Refuse a table a step would stand in front of, in whatever figure or check.

    A name with a schema before it is one quoted name here, and no step's.
    """
    for table in tables:
        if _is_step(_alike(table)):
            raise FlowSqlError(
                f"the table '{table}' has the name of a step in the flow's own statements, "
                "which would be read in its place: a flow cannot read a table of that name"
            )


def _alike(name: str) -> str:
    """``name`` as the most forgiving engine compares it.

    Case is no matter to any that folds; to a collation neither may accents be, the two i of
    Turkish or a space at the end. A name refused for nothing is better than a figure of
    another table.
    """
    plain = unicodedata.normalize("NFKD", name.casefold().replace("ı", "i"))
    return "".join(c for c in plain if not unicodedata.combining(c)).rstrip()


def _pairs(link: Link, table_of: Mapping[str, str]) -> Iterator[tuple[str, str, str, str]]:
    """The columns a link holds equal: table, other table, column, other column."""
    start, end = table_of[link.from_], table_of[link.to]
    if link.match is not None:
        for column, other in link.match.items():
            yield start, end, column, other
    if link.through is not None:
        for match, table in ((link.through.from_, start), (link.through.to, end)):
            for column, other in match.items():
                yield link.through.table, table, column, other


@dataclass(frozen=True)
class _Lines:
    """The rows a record is divided along: their columns that name it, and the next one.

    ``near`` is pairs, a column of the rows and the record's that it equals: where a record
    names the next ones itself, two of its columns may name the same one of theirs.
    """

    table: str
    near: tuple[tuple[str, str], ...]
    far: Mapping[str, str]
    share: str | None


@dataclass(frozen=True)
class _Asked:
    """What one figure is read with: its steps by their short names, and the last SELECT."""

    steps: Sequence[tuple[str, exp.Query]]
    last: exp.Query
    columns: Sequence[str]
    moments: Sequence[str]


class FlowWriter:
    """Writes the statements of one checked flow."""

    def __init__(self, flow: Flow, checked: CheckedFlow, by: View = "stage") -> None:
        self._flow = flow
        self._checked = checked
        #: Of a flow that says no place the views are one, letter for letter.
        self._by_place = by == "place" and flow.says_places
        try:
            # Its values are written into the SQL. A flow that was read holds only what
            # there is; one made without being validated may hold anything.
            said_rules(flow.rules)
            self._rules = flow.counted_by
        except (FlowError, RulesError) as e:
            raise FlowSqlError(str(e)) from e
        self._values = {
            _placeholder_of(stage): stage.becomes
            for stage in flow.stages
            if stage.becomes is not None
        }
        if flow.clock is not None:
            if flow.dialect not in _ON_ITS_CLOCK:
                raise FlowSqlError(f"clock: it cannot be written for {flow.dialect}")
            self._values |= {_CLOCK_DAY: flow.clock.day, _CLOCK_COLUMNS: flow.clock.columns}

    # -- a flow with moments ----------------------------------------------

    def of_moves(self) -> Iterator[tuple[tuple[Figure, str | None], _Asked]]:
        of_stages = self._entries()
        entries = self._in_view(of_stages)
        visits = [*entries, self._visits()]
        counted = self._parsed("SELECT COUNT(DISTINCT id) FROM entries").where(
            _before("moment", "at")
        )
        yield ("counted", None), _Asked(entries, counted, ["objects"], ["at"])

        by_stage = "SELECT stage, COUNT(*) FROM visits GROUP BY stage"
        stock = self._parsed(by_stage).where(*standing_at())
        yield ("stock", None), _Asked(visits, stock, ["stage", "objects"], ["at"])

        window = ["from", "to"]
        flows: tuple[tuple[Figure, str], ...] = (("inflow", "entered"), ("outflow", "left_at"))
        for figure, moment in flows:
            moved = self._parsed(by_stage).where(*_within(moment))
            yield (figure, None), _Asked(visits, moved, ["stage", "objects"], window)
        went = self._parsed(
            "SELECT stage, next_stage, COUNT(*) FROM visits GROUP BY stage, next_stage"
        ).where(*_within("left_at"))
        yield (
            ("transitions", None),
            _Asked(visits, went, ["from_stage", "to_stage", "objects"], window),
        )

        for name, measure in self._flow.measures.items():
            documents = [("documents", self._documents(measure, self._checked.measures[name]))]
            totals = self._parsed(_TOTALS)
            if measure.at:
                documents.append(("dates", self._dates(measure)))
                undated = self._parsed("SELECT COUNT(*) FROM dates WHERE moment IS NULL")
                yield ("undated", name), _Asked(documents, undated, ["documents"], [])
                totals = self._parsed(_TOTALS_BY).where(_before("moment", "at", "m"))
            amount = self._parsed(_AMOUNT).where(*standing_at("v"))
            yield (
                ("amount", name),
                _Asked(
                    [*visits, *documents, ("totals", totals)],
                    amount,
                    ["stage", "amount", "objects"],
                    ["at"],
                ),
            )

        # What was left in a window was left for a next stage.
        if self._rules.days == "calendar":
            day = _DAY[self._flow.dialect]
            ends = {end: day.format(moment=f"v.{end}") for end in ("entered", "left_at")}
            moves = self._parsed(_MOVES_BY_DAY.format(**ends)).where(*_within("left_at", "v"))
        else:
            moves = self._parsed("SELECT stage, next_stage, entered, left_at FROM visits").where(
                *_within("left_at")
            )
        steps, last = _DAYS[self._flow.dialect]
        timed = [(name, self._parsed(text)) for name, text in steps]
        yield (
            ("days", None),
            _Asked(
                [*visits, ("moves", moves), *timed],
                self._parsed(last),
                ["from_stage", "to_stage", "days"],
                window,
            ),
        )

        # A stage's figure in either view: from its own entries.
        visits = [*of_stages, self._visits()]
        for late in self._flow.late:
            share = self._parsed(_LATE).where(
                exp.column("stage", table="v").eq(exp.Literal.string(late.stage)),
                *_within("entered", "v"),
            )
            columns = ["late_share", "judged", "undated"]
            yield (
                ("late", late.stage),
                _Asked([*visits, *self._limits(late)], share, columns, window),
            )

    def _entries(self) -> list[tuple[str, exp.Query]]:
        """The steps up to every entry an object made, each as the rules leave it."""
        dated: list[exp.Select] = []
        logged: list[exp.Select] = []
        for step, stage in enumerate(self._flow.stages, 1):
            entered = [
                exp.alias_(exp.Literal.number(step), "step"),
                exp.alias_(exp.Literal.string(stage.id), "stage"),
            ]
            if stage.log is not None:
                logged += self._logged(stage, entered)
            else:
                assert stage.at is not None  # held by the model: a stage with a moment
                moment = exp.alias_(self._moment(stage.at, "x"), "moment")
                dated += self._reaching(stage.object, [*entered, moment])
        steps: list[tuple[str, exp.Query]] = []
        remaining: list[exp.Select] = []
        day = _DAY[self._flow.dialect]
        if dated:
            entered_with = "MIN(moment)" if self._rules.entry == "first" else "MAX(moment)"
            firsts = _FIRSTS.format(moment=entered_with, day=day.format(moment=entered_with))
            steps += [
                ("dated", all_of(dated)),
                ("firsts", self._parsed(firsts)),
                ("kept", self._in_order() if self._rules.backdated == "dropped" else self._all()),
            ]
            remaining.append(self._parsed("SELECT id, step, stage, moment, on_day FROM kept"))
        if logged:
            steps.append(("logged", all_of(logged)))
            # A log row reached through two lines, or by two routes, is one entry.
            said = _SAID.format(day=day.format(moment="moment"))
            remaining.append(self._parsed(said))
        return [
            *steps,
            ("still_in", all_of(remaining)),
            ("stands_at", self._parsed(_STANDS)),
            ("in_turn", self._parsed(_TURNS)),
            ("entries", self._parsed(_ENTRIES)),
        ]

    def _in_view(self, steps: list[tuple[str, exp.Query]]) -> list[tuple[str, exp.Query]]:
        """The steps up to every entry into what the view is by, from those into stages."""
        return self._gathered(steps) if self._by_place else steps

    def _gathered(self, steps: list[tuple[str, exp.Query]]) -> list[tuple[str, exp.Query]]:
        """The same steps up to every entry into a place, from those up to every entry."""
        *before, (_, entries) = steps
        place = exp.Case(
            this=exp.column("stage"),
            ifs=[
                exp.If(this=exp.Literal.string(stage), true=exp.Literal.string(name))
                for name, stages in self._flow.places.items()
                for stage in stages
            ],
        )
        in_place = exp.select("id", "step", exp.alias_(place, "stage"), "moment", "written").from_(
            as_written("stage_entries")
        )
        return [
            *before,
            ("stage_entries", entries),
            ("in_place", in_place),
            ("place_turns", self._parsed(_PLACE_TURNS)),
            ("entries", self._parsed(_PLACE_ENTRIES)),
        ]

    def _in_order(self) -> exp.Query:
        """The dated entries no further dated stage was entered before."""
        return self._parsed(_KEPT)

    def _all(self) -> exp.Query:
        return self._parsed("SELECT id, step, stage, moment, on_day FROM firsts")

    def _visits(self) -> tuple[str, exp.Query]:
        return "visits", self._parsed(_VISITS)

    def _dates(self, measure: FlowMeasure) -> exp.Query:
        """The moment each of the ``documents`` of a measure counts from."""
        turns = range(1, len(measure.at) + 1)
        first = _first_of([f"MIN(at_{turn})" for turn in turns])
        return self._parsed(_DATES.format(first=first))

    def _limits(self, late: Late) -> list[tuple[str, exp.Query]]:
        """The steps up to ``earliest``: the date each followed object is held against."""
        due: list[exp.Select] = []
        for turn, after in enumerate(late.after, 1):
            what = [
                exp.alias_(exp.Literal.number(turn), "turn"),
                exp.alias_(self._moment(after.column, "x"), "due"),
            ]
            due += self._reaching(after.object, what)
        turns = range(1, len(late.after) + 1)
        first = _first_of([f"MIN(CASE WHEN turn = {turn} THEN due END)" for turn in turns])
        limits: list[tuple[str, exp.Query]] = [("limits", all_of(due))]
        meant = self._meant()
        if meant != "due":
            deadlines = f"SELECT id, turn, {meant} AS due FROM limits"  # noqa: S608 - our own words
            limits.append(("deadlines", self._parsed(deadlines)))
        earliest = _EARLIEST.format(first=first, dates=limits[-1][0])
        return [*limits, ("earliest", self._parsed(earliest))]

    def _meant(self) -> str:
        """The last moment that is in time for a date ``due``.

        Of each date before the earliest is taken: a day whose end is meant is later than a
        time in it. The days of grace move every date alike, so for them it is no matter.
        """
        dialect, meant = self._flow.dialect, "due"
        if self._rules.due_day == "end":
            day = _DAY[dialect].format(moment="due")
            meant = f"CASE WHEN due = {day} THEN {_END_OF_DAY[dialect]} ELSE due END"
        if self._rules.grace_days:
            meant = _LATER[dialect].format(moment=meant, days=self._rules.grace_days)
        return meant

    def _logged(self, stage: Stage, entered: Sequence[exp.Expr]) -> list[exp.Select]:
        log = self._flow.logs[stage.log or ""]
        said = [
            *_equal("l", "x", log.match),
            exp.EQ(this=column_of(log.new, "l"), expression=value_of(_placeholder_of(stage))),
            *holding(self._checked.logs[stage.log or ""], "l"),
        ]
        moment = exp.alias_(self._moment(log.at, "l"), "moment")
        return self._reaching(stage.object, [*entered, moment], (log.table, "l", said))

    def _documents(self, measure: FlowMeasure, checked: exp.Expr) -> exp.Query:
        """Each document of a measure on each way to a followed object, with the part that goes it.

        Beside each part are the dates the document may count from: ``at_1``, then ``at_2``.
        """
        name, followed = measure.object, self._flow.objects[self._flow.follows]
        # A route written twice is one route.
        routes = [list(r) for r in dict.fromkeys(map(tuple, self._flow.objects[name].via))]
        queries: list[exp.Select] = []
        for route in routes if name != self._flow.follows else [[]]:
            query = exp.select().from_(table_as(self._flow.objects[name].table, "x"))
            query, aliases, parts = self._divided(query, name, route, routes)
            conditions = holding(self._checked.objects[name], "x")
            if conditions:
                query = query.where(*conditions, copy=False)
            amount = under(checked, "x")
            for part in parts:
                amount = exp.Mul(this=_bracketed(amount), expression=part)
            query = query.select(
                exp.alias_(column_of(followed.key, aliases[self._flow.follows]), "id"),
                exp.alias_(column_of(self._flow.objects[name].key, "x"), "document"),
                exp.alias_(amount, "amount"),
                *(
                    exp.alias_(self._moment(date.column, aliases[date.object]), f"at_{turn}")
                    for turn, date in enumerate(measure.at, 1)
                ),
            )
            queries.append(query)
        return all_of(queries)

    def _divided(
        self, query: exp.Select, name: str, route: list[str], routes: list[list[str]]
    ) -> tuple[exp.Select, dict[str, str], list[exp.Expr]]:
        """``query`` joined along ``route``, each object's alias, and the parts to multiply.

        As :meth:`_walk`, with the lines of each step weighed. ``routes`` are all
        the object has: a record they part at is divided among the links it leaves by.
        """
        at, aliases, parts = name, {name: "x"}, list[exp.Expr]()
        for index, step in enumerate(route):
            link, alias = self._flow.links[step], aliases[at]
            others = {r[index] for r in routes if r[:index] == route[:index]} - {step}
            if others:
                # It leaves by this one, or it would not be joined: never a division by zero.
                ways: exp.Expr = exp.Literal.number(1)
                for other in sorted(others):
                    ways = exp.Add(this=ways, expression=self._leaves(other, at, alias))
                parts.append(exp.Div(this=self._weight(None, ""), expression=exp.paren(ways)))
            reached = link.to if at == link.from_ else link.from_
            table, new = self._flow.objects[reached].table, f"r{index}"
            lines = self._divided_by(link, at)
            if lines is None:
                on = _equal(alias, new, link.match or {})
            else:
                between = f"t{index}"
                on = _numbered(between, "near", alias, [own for _, own in lines.near])
                query = query.join(
                    self._weighed(lines).subquery(bare_alias(between)),
                    on=exp.and_(*on),
                    join_type="inner",
                )
                parts.append(exp.column("part", table=between))
                on = _numbered(between, "far", new, lines.far.values())
            on += holding(self._checked.objects[reached], new)
            query = _joined(query, table, new, on)
            at, aliases[reached] = reached, new
        return query, aliases, parts

    def _lines(self, link: Link, at: str) -> _Lines | None:
        """What a record of ``at`` is divided along; nothing where it names the next one itself."""
        if link.through is not None:
            near, far = link.through.from_, link.through.to
            if at != link.from_:
                near, far = far, near
            return _Lines(link.through.table, tuple(near.items()), far, link.through.share)
        if at == link.from_:
            return None
        rows = self._flow.objects[link.from_]
        match = tuple((link.match or {}).items())
        return _Lines(rows.table, match, {rows.key: rows.key}, link.share)

    def _divided_by(self, link: Link, at: str) -> _Lines | None:
        """The lines a record of ``at`` is divided by, or nothing where it is not divided.

        Where it names the next one itself there are none, and each record it names is given
        the whole. The rules' equal divides it there too: the records it names are its lines.
        One named by its key is one record, and there is nothing to divide.
        """
        lines, match = self._lines(link, at), link.match or {}
        if lines is not None or self._rules.shared != "equal":
            return lines
        named = self._flow.objects[link.to]
        if named.key in match.values():
            return None
        # Two columns of the record may name the same one of the next: both have to hold.
        near = tuple((theirs, own) for own, theirs in match.items())
        return _Lines(named.table, near, {named.key: named.key}, None)

    def _weighed(self, lines: _Lines) -> exp.Select:
        """Each line, and its part of all the lines of the record it is of.

        All of them, whatever they lead to. Lines that weigh nothing in all have no
        part to give (NULL, which no sum adds), so what they lead to is nobody's.

        Where the rules say equal, each different record the lines name has the same part,
        whatever they weigh and however many name it. Those that name none are one such.
        """
        if self._rules.shared == "equal":
            return self._evenly(lines)
        whole = exp.Window(
            this=exp.Sum(this=self._weight(lines.share, "l")),
            partition_by=[column_of(column, "l") for column, _ in lines.near],
        )
        part = exp.Div(
            this=self._weight(lines.share, "l"),
            expression=exp.Nullif(this=whole, expression=exp.Literal.number(0)),
        )
        return exp.select(
            *(exp.alias_(column_of(c, "l"), f"near_{n}") for n, (c, _) in enumerate(lines.near)),
            *(exp.alias_(column_of(c, "l"), f"far_{n}") for n, c in enumerate(lines.far)),
            exp.alias_(part, "part"),
        ).from_(table_as(lines.table, "l"))

    def _evenly(self, lines: _Lines) -> exp.Select:
        """Each different record the lines of a record name, and one part of as many.

        A line names one with every column of its key. The others name none, whatever they
        hold of a key, and are together one part.
        """
        near = [column_of(column, "l") for column, _ in lines.near]
        far: list[exp.Expr] = [column_of(column, "l") for column in lines.far]
        if len(far) > 1:
            whole = exp.and_(*given_in(lines.far, "l"))
            far = [exp.case().when(whole.copy(), column) for column in far]
        # Counted after the grouping: a row for each pair of records, not for each line.
        ways = exp.Window(this=exp.Count(this=exp.Star()), partition_by=list(dict.fromkeys(near)))
        pairs = dict.fromkeys([*near, *far])
        return (
            exp.select(
                *(exp.alias_(column.copy(), f"near_{n}") for n, column in enumerate(near)),
                *(exp.alias_(column.copy(), f"far_{n}") for n, column in enumerate(far)),
                exp.alias_(exp.Div(this=self._weight(None, ""), expression=ways), "part"),
            )
            .from_(table_as(lines.table, "l"))
            .group_by(*(column.copy() for column in pairs))
        )

    def _weight(self, share: str | None, alias: str) -> exp.Expr:
        """What a line weighs: its share, or 1."""
        weight = exp.Literal.number(1) if share is None else column_of(share, alias)
        kind = exp.DataType.build(_WEIGHT[self._flow.dialect], dialect=self._flow.dialect)
        return exp.Cast(this=weight, to=kind)

    def _leaves(self, step: str, at: str, alias: str) -> exp.Expr:
        """1 when the record ``alias`` of ``at`` names a next one by the link ``step``, else 0."""
        lines = self._lines(self._flow.links[step], at)
        if lines is None:
            named = given_in(self._flow.links[step].match or {}, alias)
        else:
            on = [*_equal("w", alias, dict(lines.near)), *given_in(lines.far, "w")]
            any_line = exp.select("1").from_(table_as(lines.table, "w")).where(*on)
            named = [exp.Exists(this=any_line)]
        return exp.paren(
            exp.case().when(exp.and_(*named), exp.Literal.number(1)).else_(exp.Literal.number(0))
        )

    def _reaching(
        self,
        name: str,
        what: Sequence[exp.Expr],
        beside: tuple[str, str, list[exp.Expr]] | None = None,
    ) -> list[exp.Select]:
        """One SELECT for each route of an object: the followed object's key as ``id``, and ``what``.

        The object is ``x``. ``beside`` is a table joined to it first.
        """
        routes = self._flow.objects[name].via if name != self._flow.follows else [[]]
        key = self._flow.objects[self._flow.follows].key
        queries: list[exp.Select] = []
        for route in routes:
            query = exp.select().from_(table_as(self._flow.objects[name].table, "x"))
            if beside is not None:
                table, alias, on = beside
                query = _joined(query, table, alias, on)
            query, last = self._walk(query, name, route)
            conditions = holding(self._checked.objects[name], "x")
            if conditions:
                query = query.where(*conditions, copy=False)
            columns = [exp.alias_(column_of(key, last), "id"), *(one.copy() for one in what)]
            queries.append(query.select(*columns))
        return queries

    def _walk(self, query: exp.Select, name: str, route: list[str]) -> tuple[exp.Select, str]:
        """``query`` joined along ``route`` to the followed object, and that object's alias."""
        at, alias = name, "x"
        for index, step in enumerate(route):
            link = self._flow.links[step]
            forward = at == link.from_
            reached = link.to if forward else link.from_
            table, new = self._flow.objects[reached].table, f"r{index}"
            if link.through is not None:
                near, far = link.through.from_, link.through.to
                if not forward:
                    near, far = far, near
                between = f"t{index}"
                query = _joined(query, link.through.table, between, _equal(between, alias, near))
                on = _equal(between, new, far)
            else:
                start, end = (alias, new) if forward else (new, alias)
                on = _equal(start, end, link.match or {})
            on += holding(self._checked.objects[reached], new)
            query = _joined(query, table, new, on)
            at, alias = reached, new
        return query, alias

    # -- a flow of today's states -----------------------------------------

    def of_today(self) -> Iterator[tuple[tuple[Figure, str | None], _Asked]]:
        followed = self._flow.objects[self._flow.follows]

        def standing(*names: exp.Expr, where: list[exp.Expr]) -> exp.Select:
            query = exp.select(*names, exp.Count(this=exp.Star()))
            query = query.from_(table_as(followed.table, "x"))
            conditions = [*holding(self._checked.objects[self._flow.follows], "x"), *where]
            return query.where(*conditions) if conditions else query

        yield ("counted", None), _Asked([], standing(where=[]), ["objects"], [])
        # Each stage on its own: an object two conditions hold for shows in both, and
        # the stocks then add up to more than what counts. In a place it is once, by
        # however many of the place's stages it stands there.
        within = (
            self._flow.places
            if self._by_place
            else {stage.id: (stage.id,) for stage in self._flow.stages}
        )
        stock = [
            standing(exp.Literal.string(name), where=[self._any_of(stages)])
            for name, stages in within.items()
        ]
        yield ("stock", None), _Asked([], all_of(stock), ["stage", "objects"], [])

    def _any_of(self, stages: Sequence[str]) -> exp.Expr:
        """That a record stands in one of ``stages`` now."""
        holds = holding([self._checked.today[stage] for stage in stages], "x")
        return holds[0] if len(holds) == 1 else exp.paren(exp.or_(*holds))

    # -- a statement -------------------------------------------------------

    def apart(self, asked: _Asked) -> FlowQuery:
        """The statement of one figure."""
        return self._query(asked.steps, asked.last.copy(), asked.columns, asked.moments)

    def whole(self, figures: Mapping[tuple[Figure, str | None], _Asked]) -> WholeRead:
        """Every figure of ``figures`` in one statement, each step in it once.

        A step is the same as another when its text is, once the steps it reads are called
        what they are here. One of a name another text has already, as a second measure's
        ``documents``, is that name and a number, and so in what reads it.

        A row says which figure it is of (``figure``) and of which measure or stage
        (``of_which``), and holds that figure's own columns under their own names, nothing in
        the others. So no two kinds of thing share a column, whose one type would change the
        other's values: for that each measure's amount has a column of its own.
        """
        called: dict[str, str] = {}  # each step's text, and its name here
        texts: dict[int, str] = {}
        kept: list[exp.Query] = []  # so that no two of them ever have one id
        steps: dict[str, exp.Query] = {}
        parts: list[tuple[exp.Select, dict[str, exp.Expr]]] = []
        own: dict[tuple[Figure, str | None], dict[str, str]] = {}
        kinds = {"figure": "name", "of_which": "name"}
        measures = list(self._flow.measures)
        for (figure, of), asked in figures.items():
            here: dict[str, str] = {}
            for name, step in asked.steps:
                step = _reading(step, here)
                # The figures share most of their steps, which are written once.
                text = texts.get(id(step)) or step.sql(dialect=self._flow.dialect)
                texts[id(step)] = text
                kept.append(step)
                if text not in called:
                    called[text] = _free(name, steps)
                    steps[called[text]] = step
                here[name] = called[text]
            own[figure, of] = {
                column: f"amount_{measures.index(of) + 1}" if column == "amount" and of else column
                for column in asked.columns
            }
            for column, name in own[figure, of].items():
                kinds[name] = (
                    "name" if column in _NAMES else "number" if column in _NUMBERS else "count"
                )
            said: dict[str, exp.Expr] = {"figure": exp.Literal.string(figure)}
            if of is not None:
                said["of_which"] = exp.Literal.string(of)
            for select in _selects(_reading(asked.last.copy(), here)):
                given = (column.unalias() for column in select.expressions)
                parts.append(
                    (select, said | dict(zip(own[figure, of].values(), given, strict=True)))
                )
        for select, said in parts:
            select.set(
                "expressions",
                [said[n] if n in said else self._nothing(k) for n, k in kinds.items()],
            )
        taken = {moment for asked in figures.values() for moment in asked.moments}
        moments = [moment for moment in ("at", "from", "to") if moment in taken]
        last = all_of([select for select, _ in parts])
        return WholeRead(self._query(list(steps.items()), last, list(kinds), moments), own)

    # -- a history ---------------------------------------------------------

    def history(self, count: int) -> HistoryRead:
        """What stood and counted at ``count`` moments, and what entered before each.

        One moment or fifty, the flow's steps are in it once. A moment and the start of its
        window are values the caller binds (``to_0``, ``from_0`` and so on); only their
        number is written.
        """
        steps = [*self._in_view(self._entries()), self._visits(), ("moments", self._moments(count))]
        parts: list[exp.Select] = []
        for figure, text in _THEN.items():
            select = self._parsed(text)
            turn, *stage, objects = select.expressions
            said = [exp.Literal.string(figure), turn, *(stage or [self._nothing("name")]), objects]
            select.set("expressions", said)
            parts.append(select)
        ends = [name for turn in range(count) for name in _window_of(turn)]
        # Oracle's one row to select a value from, which is no table of the definition's.
        beside = [_DUAL] if self._flow.dialect == "oracle" else []
        columns = ["figure", "moment", "stage", "objects"]
        return HistoryRead(self._query(steps, all_of(parts), columns, ends, beside=beside), count)

    def _moments(self, count: int) -> exp.Query:
        """A row for each moment: its number, and the window that ends at it."""
        kind = exp.DataType.build(_MOMENT[self._flow.dialect], dialect=self._flow.dialect)
        rows: list[exp.Select] = []
        for turn in range(count):
            starts, ends = (
                exp.Cast(this=value_of(name), to=kind.copy()) for name in _window_of(turn)
            )
            row = exp.select(
                exp.alias_(exp.Literal.number(turn), "turn"),
                exp.alias_(starts, "starts_at"),
                exp.alias_(ends, "ends_at"),
            )
            rows.append(row.from_(_DUAL) if self._flow.dialect == "oracle" else row)
        return all_of(rows)

    def _nothing(self, kind: str) -> exp.Expr:
        dialect = self._flow.dialect
        return exp.Cast(
            this=exp.Null(), to=exp.DataType.build(_NOTHING[dialect][kind], dialect=dialect)
        )

    def _query(
        self,
        steps: Sequence[tuple[str, exp.Query]],
        last: exp.Query,
        columns: Sequence[str],
        moments: Sequence[str],
        numbers: Sequence[str] = (),
        beside: Sequence[str] = (),
    ) -> FlowQuery:
        """``last`` after ``steps``, its output columns called ``columns``.

        ``steps`` go by their short names, and are written by those of the statements.
        ``beside`` is what it may read that is neither a step nor a table of the definition's.
        """
        steps = [(as_written(name), step) for name, step in steps]
        for select in _selects(last):
            for column, name in zip(list(select.expressions), columns, strict=True):
                column.replace(exp.alias_(column.unalias().copy(), quoted(name)))
        for name, step in steps:
            assert _is_step(name), name  # or a table of that name would not be refused
            last = last.with_(name, as_=step, copy=False)
        for identifier in last.find_all(exp.Identifier):
            if _LIKE_A_VALUE.search(identifier.name):
                raise FlowSqlError(
                    f"the name '{identifier.name}' cannot be told from a value when the "
                    "statement's values are bound"
                )
        named = {value.name for value in last.find_all(exp.Var)}
        sql = last.sql(dialect=self._flow.dialect, pretty=True, comments=False)
        # Only what it names: the gateway's binder refuses a value nothing asks for.
        values = {name: said for name, said in self._values.items() if f":{name}" in named}
        self._own_tables(sql, [*moments, *values, *numbers], [name for name, _ in steps], beside)
        return FlowQuery(
            sql=sql,
            columns=tuple(columns),
            moments=tuple(moments),
            values=values,
            numbers=tuple(numbers),
        )

    def _own_tables(
        self, sql: str, names: Sequence[str], steps: Sequence[str], beside: Sequence[str]
    ) -> None:
        """Hold a finished statement to the definition's tables (``reads_only``).

        ``:from`` is a keyword to a parser, not a name. So the statement is read as a
        driver gets it: the gateway's own binder puts a placeholder where it would bind
        a value, for exactly the names the statement says it takes, and refuses any other.
        """
        # MySQL's %s is no SQL; to the parser a ? is the same value.
        style = "postgresql" if self._flow.dialect == "postgres" else "mssql"
        try:
            bound, _ = bind_named_params(sql, dict.fromkeys(names, 0), style)
        except ValueError:
            raise FlowSqlError(
                "a statement written for the flow names a value it does not take"
            ) from None
        try:
            reads_only(bound, self._flow.dialect, [*self._flow.tables, *beside], steps)
        except DatasetSqlError as e:
            raise FlowSqlError(f"a statement of the flow is not handed out: {e}") from None

    def _parsed(self, text: str) -> exp.Select:
        """A step of this module's own, as the flow's dialect reads it.

        What such a text reads is other steps and nothing else, by their short names: a table
        of the database's is never named in one (``table_as``).
        """
        tree = sqlglot.parse_one(text, dialect=self._flow.dialect)
        assert isinstance(tree, exp.Select)
        for step in tree.find_all(exp.Table):
            step.set("this", exp.to_identifier(as_written(step.name)))
        return tree

    def _moment(self, column: str, alias: str) -> exp.Expr:
        dialect = self._flow.dialect
        if self._flow.clock is None:
            kind = exp.DataType.build(_MOMENT[dialect], dialect=dialect)
            return exp.Cast(this=column_of(column, alias), to=kind)
        names: dict[str, exp.Expr] = {"tj_column": column_of(column, alias)}
        names |= {name: value_of(name) for name in (_CLOCK_DAY, _CLOCK_COLUMNS)}
        text = _ON_ITS_CLOCK[dialect].format(
            column="tj_column", day=_CLOCK_DAY, columns=_CLOCK_COLUMNS
        )
        return sqlglot.parse_one(text, dialect=dialect).transform(
            lambda node: names[node.name].copy() if isinstance(node, exp.Column) else node
        )


_FIRSTS = (
    "SELECT id, step, stage, {moment} AS moment, {day} AS on_day FROM dated "
    "WHERE moment IS NOT NULL GROUP BY id, step, stage"
)
# On an earlier day; or that day at an earlier time, which a moment that is a day has not.
_KEPT = (
    "SELECT f.id, f.step, f.stage, f.moment, f.on_day FROM firsts f WHERE NOT EXISTS ("
    "SELECT 1 FROM firsts g WHERE g.id = f.id AND g.step > f.step AND "
    "(g.moment < f.on_day OR (g.moment < f.moment AND g.moment > g.on_day)))"
)
_SAID = (
    "SELECT DISTINCT id, step, stage, moment, {day} AS on_day FROM logged WHERE moment IS NOT NULL"
)
# A day comes before the times of its own stage, so all that is before it here is of earlier
# ones. A window and not a join of the step with itself, which was tried: with 50,000 objects
# DuckDB took a minute for each figure.
_STANDS = (
    "SELECT r.id, r.step, r.stage, r.moment AS written, "
    "CASE WHEN r.moment > r.on_day THEN r.moment ELSE COALESCE("
    "MAX(CASE WHEN r.moment > r.on_day THEN r.moment END) OVER ("
    "PARTITION BY r.id, r.on_day ORDER BY r.step, r.moment "
    "ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), r.moment) END AS moment FROM still_in r"
)
_TURNS = (
    "SELECT id, step, stage, moment, written, "
    "LAG(step) OVER (PARTITION BY id ORDER BY moment, step, written) AS stood_in FROM stands_at"
)
_ENTRIES = (
    "SELECT id, step, stage, moment, written FROM in_turn "
    "WHERE stood_in IS NULL OR stood_in <> step"
)
_PLACE_TURNS = (
    "SELECT id, step, stage, moment, written, "
    "LAG(stage) OVER (PARTITION BY id ORDER BY moment, step) AS stood_in FROM in_place"
)
_PLACE_ENTRIES = (
    "SELECT id, step, stage, moment, written FROM place_turns "
    "WHERE stood_in IS NULL OR stood_in <> stage"
)
_VISITS = (
    "SELECT id, stage, moment AS entered, written, "
    "LEAD(moment) OVER (PARTITION BY id ORDER BY moment, step) AS left_at, "
    "LEAD(stage) OVER (PARTITION BY id ORDER BY moment, step) AS next_stage FROM entries"
)
# What entered and what left it, each as the day it was on.
_MOVES_BY_DAY = (
    "SELECT v.stage, v.next_stage, {entered} AS entered, {left_at} AS left_at FROM visits v"
)
_TOTALS = "SELECT id, SUM(amount) AS amount FROM documents GROUP BY id"
# A document's earliest, over the records it passes on every way it goes.
_DATES = "SELECT document, {first} AS moment FROM documents GROUP BY document"
_TOTALS_BY = (
    "SELECT d.id, SUM(d.amount) AS amount FROM documents d "
    "JOIN dates m ON m.document = d.document GROUP BY d.id"
)
# Beside the amount, how many of those standing there have a part in it.
_AMOUNT = (
    "SELECT v.stage, COALESCE(SUM(t.amount), 0), COUNT(t.amount) FROM visits v "
    "LEFT JOIN totals t ON t.id = v.id GROUP BY v.stage"
)
_EARLIEST = "SELECT id, {first} AS due FROM {dates} GROUP BY id"
# An entry with no date to be late after is neither late nor in time: left out, and counted.
# By what its column said: a day is not late that day for standing after some time in it.
_LATE = (
    "SELECT AVG(CASE WHEN v.written > e.due THEN 1.0 WHEN v.written <= e.due THEN 0.0 END), "
    "COUNT(e.due), COUNT(*) - COUNT(e.due) FROM visits v LEFT JOIN earliest e ON e.id = v.id"
)

#: The last SELECTs of a history, by figure: each as the figure's own, at every moment at once.
_THEN: dict[PastFigure, str] = {
    "stock": "SELECT m.turn, v.stage, COUNT(*) FROM visits v JOIN moments m "
    "ON v.entered < m.ends_at AND (v.left_at IS NULL OR v.left_at >= m.ends_at) "
    "GROUP BY m.turn, v.stage",
    "counted": "SELECT m.turn, COUNT(DISTINCT e.id) FROM entries e JOIN moments m "
    "ON e.moment < m.ends_at GROUP BY m.turn",
    "inflow": "SELECT m.turn, v.stage, COUNT(*) FROM visits v JOIN moments m "
    "ON v.entered >= m.starts_at AND v.entered < m.ends_at GROUP BY m.turn, v.stage",
}
_DUAL = "DUAL"


def _window_of(turn: int) -> tuple[str, str]:
    """What the start and the end of a history's window are bound by."""
    return f"from_{turn}", f"to_{turn}"


def _first_of(dates: Sequence[str]) -> str:
    """The first of some dates that there is. COALESCE takes two or more on two of the engines."""
    return dates[0] if len(dates) == 1 else f"COALESCE({', '.join(dates)})"


def _placeholder_of(stage: Stage) -> str:
    return f"becomes_{stage.id}"


def value_of(name: str) -> exp.Expr:
    # Not a Placeholder: sqlglot writes that in the way of one driver of each engine
    # (%(at)s for PostgreSQL), and the gateway binds :name for all of them.
    return exp.Var(this=f":{name}")


def column_of(name: str, alias: str) -> exp.Column:
    """A column the database reports, quoted as it spells it."""
    return exp.column(quoted(name), bare_alias(alias))


def under(checked: exp.Expr, alias: str) -> exp.Expr:
    """A checked expression with ``alias`` before each of its columns."""
    tree = checked.copy()
    for column in tree.find_all(exp.Column):
        column.set("table", bare_alias(alias))
    return tree


def holding(conditions: Sequence[exp.Expr], alias: str) -> list[exp.Expr]:
    return [exp.paren(under(condition, alias)) for condition in conditions]


def _equal(own: str, other: str, match: Mapping[str, str]) -> list[exp.Expr]:
    return [
        exp.EQ(this=column_of(column, own), expression=column_of(target, other))
        for column, target in match.items()
    ]


def _numbered(lines: str, end: str, alias: str, columns: Iterable[str]) -> list[exp.Expr]:
    """``near_0``, ``near_1`` of some weighed lines, each equal to its column of a record."""
    return [
        exp.EQ(this=exp.column(f"{end}_{n}", table=lines), expression=column_of(column, alias))
        for n, column in enumerate(columns)
    ]


def given_in(columns: Iterable[str], alias: str) -> list[exp.Expr]:
    return [
        exp.Is(this=column_of(column, alias), expression=exp.Null()).not_() for column in columns
    ]


def _bracketed(tree: exp.Expr) -> exp.Expr:
    return tree if isinstance(tree, exp.Column | exp.Literal | exp.Mul) else exp.paren(tree)


def _joined(query: exp.Select, table: str, alias: str, on: list[exp.Expr]) -> exp.Select:
    return query.join(table_as(table, alias), on=exp.and_(*on), join_type="inner")


def all_of(queries: Sequence[exp.Select]) -> exp.Query:
    if len(queries) == 1:
        return queries[0]
    return exp.union(*queries, distinct=False)


def _selects(query: exp.Query) -> list[exp.Select]:
    """The SELECTs whose rows ``query`` returns."""
    if isinstance(query, exp.SetOperation):
        return [*_selects(query.left), *_selects(query.right)]
    assert isinstance(query, exp.Select)
    return [query]


def _reading(query: exp.Query, called: Mapping[str, str]) -> exp.Query:
    """``query``, reading each step by what ``called`` says it is called.

    A copy where that is anything else than it says already.
    """
    renamed = {as_written(a): as_written(b) for a, b in called.items() if a != b}
    if not any(table.name in renamed for table in query.find_all(exp.Table)):
        return query
    query = query.copy()
    for table in query.find_all(exp.Table):
        if table.name in renamed:
            table.set("this", exp.to_identifier(renamed[table.name]))
    return query


def _free(name: str, taken: Collection[str]) -> str:
    """``name``, or where it is taken the first of it and a number that is not."""
    numbered = (f"{name}_{number}" for number in count(2))
    return name if name not in taken else next(one for one in numbered if one not in taken)


def _before(column: str, moment: str, alias: str | None = None) -> exp.Expr:
    return exp.LT(this=exp.column(column, table=alias), expression=value_of(moment))


def _from(column: str, moment: str, alias: str | None = None) -> exp.Expr:
    return exp.GTE(this=exp.column(column, table=alias), expression=value_of(moment))


def standing_at(alias: str | None = None) -> list[exp.Expr]:
    """Entered before ``at``, and not left by then."""
    stays = exp.Is(this=exp.column("left_at", table=alias), expression=exp.Null())
    return [
        _before("entered", "at", alias),
        exp.paren(exp.or_(stays, _from("left_at", "at", alias))),
    ]


def _within(column: str, alias: str | None = None) -> list[exp.Expr]:
    """In the window: its start is in it and its end is not."""
    return [_from(column, "from", alias), _before(column, "to", alias)]
