"""A flow's figures written as aggregate SELECTs of its source database's dialect.

Every figure is read from the same few steps, each a common table expression:

- ``dated``: for each document that counts, on each of its routes, the followed
  object it reaches and the moment it gives. A document carries the object only
  when every object on the route counts, so each one's conditions are in the join.
- ``firsts``: a dated stage is entered once, with the first of those.
- ``kept``: a date only moves an object forward. An entry is dropped when a
  dated stage further on was entered at or before it.
- ``logged``: a stage read from a log is entered at every row that says so, and
  none of those is dropped.
- ``entries``, ``visits``: what is left, in order of time, is the object's way.
  It leaves a stage when it enters the next; on equal moments the stage earlier
  in the definition comes first.

The rules were tried on two worlds worked out by hand before this was written
(docs/plans/flows/ANALIZ.md 5.4, and spike/measures beside it).

A flow's expressions are held to the dataset compiler's allow list, and by its
checker: a column stands bare in them, and here gets the alias of its table.
Moments, and the log values a stage is read from, are placeholders the gateway
binds. The names in these statements are of three kinds: what the database
reports is quoted, what an expression's author wrote keeps its quoting, and the
steps and their columns are this module's own words, none of them reserved.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

from truejoin.adapters.outbound.sqlglot_dataset import (
    ExpressionChecker,
    bare_alias,
    quoted,
    table_as,
)
from truejoin.domain.flows.flow import Condition, Flow, Link, Stage
from truejoin.ports.dataset_sql import DatasetSqlError, TableFacts
from truejoin.ports.flow_sql import CompiledFlow, Figure, FlowQuery, FlowSqlError

#: A moment with its time of day, to the fraction the engine keeps.
_MOMENT = {
    "postgres": "TIMESTAMP",
    "mysql": "DATETIME(6)",
    "tsql": "DATETIME2",
    "oracle": "TIMESTAMP",
}

#: The median days of each move: the steps before the last, and the last. Days are
#: elapsed time, so half a day is 0.5 on every engine.
_DAYS: dict[str, tuple[tuple[tuple[str, str], ...], str]] = {
    "postgres": (
        (),
        "SELECT stage, next_stage, PERCENTILE_CONT(0.5) WITHIN GROUP "
        "(ORDER BY EXTRACT(EPOCH FROM left_at - entered) / 86400) "
        "FROM visits WHERE next_stage IS NOT NULL GROUP BY stage, next_stage",
    ),
    # MySQL has no percentile: the middle row, or the two in the middle. Divided last,
    # because its division keeps four more decimals than what it divides and no more.
    "mysql": (
        (
            (
                "moves",
                "SELECT stage, next_stage, TIMESTAMPDIFF(SECOND, entered, left_at) AS secs "
                "FROM visits WHERE next_stage IS NOT NULL",
            ),
            (
                "placed",
                "SELECT stage, next_stage, secs, "
                "ROW_NUMBER() OVER (PARTITION BY stage, next_stage ORDER BY secs) AS place, "
                "COUNT(*) OVER (PARTITION BY stage, next_stage) AS n FROM moves",
            ),
        ),
        "SELECT stage, next_stage, AVG(secs) / 86400 FROM placed "
        "WHERE place IN (FLOOR((n + 1) / 2), FLOOR((n + 2) / 2)) GROUP BY stage, next_stage",
    ),
    # SQL Server has the percentile as a window only, the same on every row of a move.
    "tsql": (
        (
            (
                "moves",
                "SELECT stage, next_stage, PERCENTILE_CONT(0.5) WITHIN GROUP "
                "(ORDER BY DATEDIFF_BIG(SECOND, entered, left_at) / 86400.0) "
                "OVER (PARTITION BY stage, next_stage) AS days "
                "FROM visits WHERE next_stage IS NOT NULL",
            ),
        ),
        "SELECT stage, next_stage, MAX(days) FROM moves GROUP BY stage, next_stage",
    ),
    # Two dates of Oracle's differ by days and their fraction, two timestamps by an interval.
    "oracle": (
        (),
        "SELECT stage, next_stage, PERCENTILE_CONT(0.5) WITHIN GROUP "
        "(ORDER BY CAST(left_at AS DATE) - CAST(entered AS DATE)) "
        "FROM visits WHERE next_stage IS NOT NULL GROUP BY stage, next_stage",
    ),
}

#: In a reported name, what the gateway's binder (``db/params.py``) would take for a value.
_LIKE_A_VALUE = re.compile(r"'|(?<![\w:]):[A-Za-z_]")

_TODAY_ONLY = (
    "the flow is read from snapshots, which keep only today's state: how many objects "
    "count and stand in each stage now, and no moment one entered or left a stage"
)


class SqlglotFlowCompiler:
    """Implements :class:`truejoin.ports.flow_sql.FlowSqlCompiler`."""

    def compile(self, flow: Flow, schema: Mapping[str, TableFacts] | None = None) -> CompiledFlow:
        """Write the figures of ``flow`` as SELECTs in its own dialect."""
        try:
            checked = _Checked.of(flow, schema)
        except DatasetSqlError as e:
            raise FlowSqlError(str(e)) from e
        writer = _Writer(flow, checked)
        today = all(stage.kind == "snapshots" for stage in flow.stages)
        return CompiledFlow(
            queries=dict(writer.of_today() if today else writer.of_moves()),
            without=_TODAY_ONLY if today else "",
            touched=checked.touched,
        )


@dataclass(frozen=True)
class _Checked:
    """A flow's expressions, parsed and held to the allow list, by what they are of."""

    touched: dict[str, frozenset[str]]
    objects: dict[str, list[exp.Expr]] = field(default_factory=dict)
    logs: dict[str, list[exp.Expr]] = field(default_factory=dict)
    today: dict[str, exp.Expr] = field(default_factory=dict)
    measures: dict[str, exp.Expr] = field(default_factory=dict)

    @classmethod
    def of(cls, flow: Flow, schema: Mapping[str, TableFacts] | None) -> _Checked:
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
                check.scalar(measure.unit, f"{place}.unit", table)
        for late in flow.late:
            if sum(other.stage == late.stage for other in flow.late) > 1:
                raise FlowSqlError(f"late.{late.stage}: written twice, and a stage has one share")
            check.known(table_of[late.after.object], late.after.column, f"late.{late.stage}")
        held.touched.update({table: frozenset(names) for table, names in check.touched.items()})
        return held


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


class _Writer:
    """Writes the statements of one checked flow."""

    def __init__(self, flow: Flow, checked: _Checked) -> None:
        self._flow = flow
        self._checked = checked
        self._values = {
            _placeholder_of(stage): stage.becomes
            for stage in flow.stages
            if stage.becomes is not None
        }

    # -- a flow with moments ----------------------------------------------

    def of_moves(self) -> Iterator[tuple[tuple[Figure, str | None], FlowQuery]]:
        entries = self._entries()
        visits = [*entries, ("visits", self._parsed(_VISITS))]
        counted = self._parsed("SELECT COUNT(DISTINCT id) FROM entries").where(
            _before("moment", "at")
        )
        yield ("counted", None), self._query(entries, counted, ["objects"], ["at"])

        by_stage = "SELECT stage, COUNT(*) FROM visits GROUP BY stage"
        stock = self._parsed(by_stage).where(*_standing())
        yield ("stock", None), self._query(visits, stock, ["stage", "objects"], ["at"])

        window = ["from", "to"]
        flows: tuple[tuple[Figure, str], ...] = (("inflow", "entered"), ("outflow", "left_at"))
        for figure, moment in flows:
            moved = self._parsed(by_stage).where(*_within(moment))
            yield (figure, None), self._query(visits, moved, ["stage", "objects"], window)
        went = self._parsed(
            "SELECT stage, next_stage, COUNT(*) FROM visits GROUP BY stage, next_stage"
        ).where(*_within("left_at"))
        yield (
            ("transitions", None),
            self._query(visits, went, ["from_stage", "to_stage", "objects"], window),
        )

        for name in self._flow.measures:
            amounts = [("documents", self._documents(name)), ("totals", self._parsed(_TOTALS))]
            amount = self._parsed(_AMOUNT).where(*_standing("v"))
            yield (
                ("amount", name),
                self._query([*visits, *amounts], amount, ["stage", "amount"], ["at"]),
            )

        steps, last = _DAYS[self._flow.dialect]
        moves = [(name, self._parsed(text)) for name, text in steps]
        yield (
            ("days", None),
            self._query(
                [*visits, *moves], self._parsed(last), ["from_stage", "to_stage", "days"], []
            ),
        )

        for late in self._flow.late:
            after = self._moment(late.after.column, "x")
            limits = [
                ("limits", _all(self._reaching(late.after.object, [exp.alias_(after, "due")]))),
                ("earliest", self._parsed(_EARLIEST)),
            ]
            share = self._parsed(_LATE).where(
                exp.column("stage", table="v").eq(exp.Literal.string(late.stage))
            )
            yield ("late", late.stage), self._query([*visits, *limits], share, ["late_share"], [])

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
        entries: list[exp.Select] = []
        if dated:
            steps += [
                ("dated", _all(dated)),
                ("firsts", self._parsed(_FIRSTS)),
                ("kept", self._parsed(_KEPT)),
            ]
            entries.append(self._parsed("SELECT id, step, stage, moment FROM kept"))
        if logged:
            steps.append(("logged", _all(logged)))
            # A log row reached through two lines, or by two routes, is one entry.
            entries.append(
                self._parsed(
                    "SELECT DISTINCT id, step, stage, moment FROM logged WHERE moment IS NOT NULL"
                )
            )
        return [*steps, ("entries", _all(entries))]

    def _logged(self, stage: Stage, entered: Sequence[exp.Expr]) -> list[exp.Select]:
        log = self._flow.logs[stage.log or ""]
        said = [
            *_equal("l", "x", log.match),
            exp.EQ(this=_column(log.new, "l"), expression=_value(_placeholder_of(stage))),
            *_holding(self._checked.logs[stage.log or ""], "l"),
        ]
        moment = exp.alias_(self._moment(log.at, "l"), "moment")
        return self._reaching(stage.object, [*entered, moment], (log.table, "l", said))

    def _documents(self, measure: str) -> exp.Query:
        """Each document a measure reads, once for each followed object it reaches."""
        name = self._flow.measures[measure].object
        what = [
            exp.alias_(_column(self._flow.objects[name].key, "x"), "document"),
            exp.alias_(_under(self._checked.measures[measure], "x"), "amount"),
        ]
        reached = [query.distinct() for query in self._reaching(name, what)]
        return _all(reached, distinct=True)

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
            conditions = _holding(self._checked.objects[name], "x")
            if conditions:
                query = query.where(*conditions, copy=False)
            columns = [exp.alias_(_column(key, last), "id"), *(one.copy() for one in what)]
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
            on += _holding(self._checked.objects[reached], new)
            query = _joined(query, table, new, on)
            at, alias = reached, new
        return query, alias

    # -- a flow of today's states -----------------------------------------

    def of_today(self) -> Iterator[tuple[tuple[Figure, str | None], FlowQuery]]:
        followed = self._flow.objects[self._flow.follows]

        def standing(*names: exp.Expr, where: list[exp.Expr]) -> exp.Select:
            query = exp.select(*names, exp.Count(this=exp.Star()))
            query = query.from_(table_as(followed.table, "x"))
            conditions = [*_holding(self._checked.objects[self._flow.follows], "x"), *where]
            return query.where(*conditions) if conditions else query

        yield ("counted", None), self._query([], standing(where=[]), ["objects"], [])
        # Each stage on its own: an object two conditions hold for shows in both, and
        # the stocks then add up to more than what counts.
        stock = [
            standing(
                exp.Literal.string(stage.id),
                where=_holding([self._checked.today[stage.id]], "x"),
            )
            for stage in self._flow.stages
        ]
        yield ("stock", None), self._query([], _all(stock), ["stage", "objects"], [])

    # -- a statement -------------------------------------------------------

    def _query(
        self,
        steps: Sequence[tuple[str, exp.Query]],
        last: exp.Query,
        columns: Sequence[str],
        moments: Sequence[str],
    ) -> FlowQuery:
        """``last`` after ``steps``, its output columns called ``columns``."""
        for select in _selects(last):
            for column, name in zip(list(select.expressions), columns, strict=True):
                column.replace(exp.alias_(column.unalias().copy(), quoted(name)))
        if steps:
            assert isinstance(last, exp.Select)
            for name, step in steps:
                last = last.with_(name, as_=step, copy=False)
        for identifier in last.find_all(exp.Identifier):
            if _LIKE_A_VALUE.search(identifier.name):
                raise FlowSqlError(
                    f"the name '{identifier.name}' cannot be told from a value when the "
                    "statement's values are bound"
                )
        return FlowQuery(
            sql=last.sql(dialect=self._flow.dialect, pretty=True, comments=False),
            columns=tuple(columns),
            moments=tuple(moments),
            values=dict(self._values),
        )

    def _parsed(self, text: str) -> exp.Select:
        """A step of this module's own, as the flow's dialect reads it."""
        tree = sqlglot.parse_one(text, dialect=self._flow.dialect)
        assert isinstance(tree, exp.Select)
        return tree

    def _moment(self, column: str, alias: str) -> exp.Expr:
        kind = exp.DataType.build(_MOMENT[self._flow.dialect], dialect=self._flow.dialect)
        return exp.Cast(this=_column(column, alias), to=kind)


_FIRSTS = (
    "SELECT id, step, stage, MIN(moment) AS moment FROM dated "
    "WHERE moment IS NOT NULL GROUP BY id, step, stage"
)
_KEPT = (
    "SELECT f.id, f.step, f.stage, f.moment FROM firsts f WHERE NOT EXISTS ("
    "SELECT 1 FROM firsts g WHERE g.id = f.id AND g.step > f.step AND g.moment <= f.moment)"
)
_VISITS = (
    "SELECT id, stage, moment AS entered, "
    "LEAD(moment) OVER (PARTITION BY id ORDER BY moment, step) AS left_at, "
    "LEAD(stage) OVER (PARTITION BY id ORDER BY moment, step) AS next_stage FROM entries"
)
_TOTALS = "SELECT id, SUM(amount) AS amount FROM documents GROUP BY id"
_AMOUNT = (
    "SELECT v.stage, COALESCE(SUM(t.amount), 0) FROM visits v "
    "LEFT JOIN totals t ON t.id = v.id GROUP BY v.stage"
)
_EARLIEST = "SELECT id, MIN(due) AS due FROM limits GROUP BY id"
# An entry with no date to be late after is an entry, and not a late one.
_LATE = (
    "SELECT AVG(CASE WHEN v.entered > e.due THEN 1.0 ELSE 0.0 END) FROM visits v "
    "LEFT JOIN earliest e ON e.id = v.id"
)


def _placeholder_of(stage: Stage) -> str:
    return f"becomes_{stage.id}"


def _value(name: str) -> exp.Expr:
    # Not a Placeholder: sqlglot writes that in the way of one driver of each engine
    # (%(at)s for PostgreSQL), and the gateway binds :name for all of them.
    return exp.Var(this=f":{name}")


def _column(name: str, alias: str) -> exp.Column:
    """A column the database reports, quoted as it spells it."""
    return exp.column(quoted(name), bare_alias(alias))


def _under(checked: exp.Expr, alias: str) -> exp.Expr:
    """A checked expression with ``alias`` before each of its columns."""
    tree = checked.copy()
    for column in tree.find_all(exp.Column):
        column.set("table", bare_alias(alias))
    return tree


def _holding(conditions: Sequence[exp.Expr], alias: str) -> list[exp.Expr]:
    return [exp.paren(_under(condition, alias)) for condition in conditions]


def _equal(own: str, other: str, match: Mapping[str, str]) -> list[exp.Expr]:
    return [
        exp.EQ(this=_column(column, own), expression=_column(target, other))
        for column, target in match.items()
    ]


def _joined(query: exp.Select, table: str, alias: str, on: list[exp.Expr]) -> exp.Select:
    return query.join(table_as(table, alias), on=exp.and_(*on), join_type="inner")


def _all(queries: Sequence[exp.Select], *, distinct: bool = False) -> exp.Query:
    if len(queries) == 1:
        return queries[0]
    return exp.union(*queries, distinct=distinct)


def _selects(query: exp.Query) -> list[exp.Select]:
    """The SELECTs whose rows ``query`` returns."""
    if isinstance(query, exp.SetOperation):
        return [*_selects(query.left), *_selects(query.right)]
    assert isinstance(query, exp.Select)
    return [query]


def _before(column: str, moment: str, alias: str | None = None) -> exp.Expr:
    return exp.LT(this=exp.column(column, table=alias), expression=_value(moment))


def _from(column: str, moment: str, alias: str | None = None) -> exp.Expr:
    return exp.GTE(this=exp.column(column, table=alias), expression=_value(moment))


def _standing(alias: str | None = None) -> list[exp.Expr]:
    """Entered before ``at``, and not left by then."""
    stays = exp.Is(this=exp.column("left_at", table=alias), expression=exp.Null())
    return [
        _before("entered", "at", alias),
        exp.paren(exp.or_(stays, _from("left_at", "at", alias))),
    ]


def _within(column: str) -> list[exp.Expr]:
    """In the window: its start is in it and its end is not."""
    return [_from(column, "from"), _before(column, "to")]
