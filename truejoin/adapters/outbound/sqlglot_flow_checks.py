"""What a flow's definition is checked with, as aggregate SELECTs of its dialect.

Beside the figures' compiler, and written from its steps (``sqlglot_flow.py``): the
same entries, visits and division, so a check looks at what the figures are read
from and not at a second reading of the definition. What each returns is said in the
port; what it means is said in ``domain/flows/checks.py``.

A thing a row is about is named by its own name in the definition, which is a plain
word. A table and a condition are not, and are given by an object's name and a place.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence

from sqlglot import exp

from truejoin.adapters.outbound.sqlglot_dataset import table_as
from truejoin.adapters.outbound.sqlglot_flow import (
    CheckedFlow,
    FlowWriter,
    all_of,
    as_written,
    column_of,
    given_in,
    holding,
    standing_at,
    under,
    value_of,
)
from truejoin.domain.flows.checks import Check, claiming, named_by_other, walked
from truejoin.domain.flows.flow import Flow
from truejoin.ports.dataset_sql import TableFacts
from truejoin.ports.flow_sql import CompiledChecks, FlowQuery

#: Whether an entry falls on another day some minutes from the database's clock, by what its
#: column said (``written``) and not by where a day stands among the times in it. The value
#: is a whole number: each engine is given it where it takes one.
_OTHER_DAY = {
    "postgres": "CAST(written AS DATE) <> "
    "CAST(written + CAST(:minutes AS INTEGER) * INTERVAL '1 MINUTE' AS DATE)",
    "mysql": "CAST(written AS DATE) <> CAST(DATE_ADD(written, INTERVAL :minutes MINUTE) AS DATE)",
    "tsql": "CAST(written AS DATE) <> CAST(DATEADD(MINUTE, :minutes, written) AS DATE)",
    # A DATE of Oracle's keeps the time of day.
    "oracle": "TRUNC(written) <> TRUNC(written + NUMTODSINTERVAL(:minutes, 'MINUTE'))",
}


class SqlglotFlowCheckCompiler:
    """Implements :class:`truejoin.ports.flow_sql.FlowCheckCompiler`."""

    def compile(self, flow: Flow, schema: Mapping[str, TableFacts] | None = None) -> CompiledChecks:
        """Write what ``flow`` is checked with as SELECTs in its own dialect."""
        return CompiledChecks(dict(_CheckWriter(flow, CheckedFlow.of(flow, schema)).checks()))


class _CheckWriter(FlowWriter):
    """Writes the checks of one checked flow."""

    def checks(self) -> Iterator[tuple[tuple[Check, str | None], FlowQuery]]:
        flow = self._flow
        today = all(stage.kind == "snapshots" for stage in flow.stages)
        entries = [] if today else self._entries()
        visits = [("visits", self._standing_today())] if today else [*entries, self._visits()]
        followed = ("followed", self._that_count(flow.follows))

        columns = ["objects", "stage", "entries"]
        yield (
            ("has_objects", None),
            self._query([*visits, followed], self._parsed(_HAS_OBJECTS), columns, []),
        )
        covered = self._parsed(_COVER)
        columns = ["in_no_stage"]
        if today:
            covered = covered.select(_how_many(self._condition("n > 1")))
            columns.append("in_several")
        yield ("stages_cover", None), self._query([*visits, followed], covered, columns, [])

        # Whatever the rules do with what goes backwards, it is counted here.
        dated = [step for step in entries if step[0] in ("dated", "firsts")]
        if dated:
            dated.append(("kept", self._in_order()))
            held = self._parsed(_ORDER)
            yield (
                ("order_holds", None),
                self._query(dated, held, ["stage", "entries", "dropped"], []),
            )

        steps = walked(flow)
        if steps:
            fans = all_of([self._fans(link, start) for link, start in steps])
            yield ("link_fans", None), self._query([], fans, ["link", "left_from", "most"], [])
        ends = named_by_other(flow)
        if ends:
            named = all_of([self._named(link, name) for link, name in ends])
            columns = ["link", "named", "most"]
            yield ("lines_name_one", None), self._query([], named, columns, [])
        others = [name for name in flow.objects if name != flow.follows]
        if others:
            reach = all_of([self._reach(name) for name in others])
            columns = ["name", "documents", "no_route", "not_counting"]
            yield ("routes_reach", None), self._query([], reach, columns, [])
        if flow.logs:
            orphans = all_of([self._orphans(name) for name in flow.logs])
            yield ("log_orphans", None), self._query([], orphans, ["name", "entries", "gone"], [])

        for name, measure in flow.measures.items():
            documents = ("documents", self._documents(measure, self._checked.measures[name]))
            if measure.object != flow.follows:
                worth = self._that_count(measure.object, self._checked.measures[name])
                given = [documents, ("parted", self._parsed(_PARTED)), ("worth", worth)]
                nobodys = self._query(given, self._parsed(_NOBODYS), ["nobodys", "whole"], [])
                yield ("nobodys", name), nobodys
            if measure.at:
                none = self._parsed("SELECT COUNT(*) - COUNT(moment), COUNT(*) FROM dates")
                steps_to = [documents, ("dates", self._dates(measure))]
                yield (
                    ("undated", f"measures.{name}"),
                    self._query(steps_to, none, ["undated", "looked_at"], []),
                )
            if name in self._checked.units:
                unit = under(self._checked.units[name], "x")
                different = exp.Count(this=exp.Distinct(expressions=[unit]))
                yield (
                    ("units", name),
                    self._query([], self._of(measure.object, different), ["units"], []),
                )
        for late in flow.late:
            none = self._parsed(_UNDATED).where(
                exp.column("stage", table="v").eq(exp.Literal.string(late.stage))
            )
            yield (
                ("undated", f"late.{late.stage}"),
                self._query([*visits, *self._limits(late)], none, ["undated", "looked_at"], []),
            )

        left_out = [
            self._left_out(name, [condition], place)
            for name in flow.objects
            for place, condition in enumerate(self._checked.objects[name])
        ]
        if left_out:
            columns = ["name", "place", "rows_out", "rows_all"]
            yield ("excluded", None), self._query([], all_of(left_out), columns, [])
        nobodys_rows = all_of([self._unclaimed(names) for names in claiming(flow).values()])
        yield (
            ("unclaimed", None),
            self._query([], nobodys_rows, ["name", "rows_out", "rows_all"], []),
        )

        small = self._parsed("SELECT stage FROM visits GROUP BY stage").having(
            exp.LT(this=exp.Count(this=exp.Star()), expression=value_of("least"))
        )
        if not today:
            small = small.where(*standing_at())
        moments = [] if today else ["at"]
        yield ("small_groups", None), self._query(visits, small, ["stage"], moments, ["least"])
        if not today:
            shifted = exp.select(
                _how_many(self._condition(_OTHER_DAY[flow.dialect])), exp.Count(this=exp.Star())
            ).from_(as_written("visits"))
            yield (
                ("clock_shift", None),
                self._query(visits, shifted, ["shifted", "entries"], [], ["minutes"]),
            )

    # -- the steps the figures have no use for ----------------------------

    def _standing_today(self) -> exp.Query:
        """Each stage an object stands in now: more than one where two conditions hold for it."""
        followed = self._flow.objects[self._flow.follows]
        standing = []
        for stage in self._flow.stages:
            stands = exp.select(
                exp.alias_(column_of(followed.key, "x"), "id"),
                exp.alias_(exp.Literal.string(stage.id), "stage"),
            ).from_(table_as(followed.table, "x"))
            conditions = [*self._checked.objects[self._flow.follows], self._checked.today[stage.id]]
            standing.append(stands.where(*holding(conditions, "x")))
        return all_of(standing)

    def _of(self, name: str, *columns: exp.Expr) -> exp.Select:
        """``columns`` over the rows of an object that count, as ``x``."""
        query = exp.select(*columns).from_(table_as(self._flow.objects[name].table, "x"))
        conditions = holding(self._checked.objects[name], "x")
        return query.where(*conditions) if conditions else query

    def _that_count(self, name: str, worth: exp.Expr | None = None) -> exp.Select:
        """The records of an object that count, and what each is worth to a measure."""
        columns = [exp.alias_(column_of(self._flow.objects[name].key, "x"), "id")]
        if worth is not None:
            columns.append(exp.alias_(under(worth, "x"), "amount"))
        return self._of(name, *columns)

    # -- a row for each link, object, log, condition and table ------------

    def _fans(self, step: str, start: str) -> exp.Select:
        """The most records one record of ``start`` leads to by a link.

        Of all of them, whether they count or not: a document is divided along
        all its lines, whatever they lead to. Where a record names the next ones
        itself, those that some record names: one nobody names is led to by none.
        """
        link = self._flow.links[step]
        lines = self._lines(link, start)
        if lines is not None:
            near = [column_of(name, "l") for name, _ in lines.near]
            far = [column_of(name, "l") for name in lines.far]
            pairs = exp.select().from_(table_as(lines.table, "l"))
            pairs = pairs.where(*given_in([*(name for name, _ in lines.near), *lines.far], "l"))
        else:
            one, other = self._flow.objects[link.from_], self._flow.objects[link.to]
            near, far = [column_of(one.key, "l")], [column_of(other.key, "r")]
            match = link.match or {}
            on = [column_of(own, "l").eq(column_of(to, "r")) for own, to in match.items()]
            pairs = exp.select().from_(table_as(one.table, "l"))
            pairs = pairs.join(table_as(other.table, "r"), on=exp.and_(*on), join_type="inner")
        named = [exp.alias_(column, f"near_{n}") for n, column in enumerate(near)]
        named += [exp.alias_(column, f"far_{n}") for n, column in enumerate(far)]
        fans = exp.select(exp.alias_(exp.Count(this=exp.Star()), "n")).from_(
            pairs.select(*named).distinct().subquery("pairs")
        )
        fans = fans.group_by(*(exp.column(f"near_{n}") for n in range(len(near))))
        most = exp.func("COALESCE", exp.Max(this=exp.column("n")), exp.Literal.number(0))
        return exp.select(exp.Literal.string(step), exp.Literal.string(start), most).from_(
            fans.subquery("fans")
        )

    def _named(self, step: str, name: str) -> exp.Select:
        """The most records of ``name`` that count and that one line of a link names.

        Those alone: the walk joins a line to no other. What several share and no line
        names does no harm, and what is empty names none.
        """
        link, one = self._flow.links[step], self._flow.objects[name]
        assert link.through is not None  # its lines are what is asked about
        columns = link.through.from_ if name == link.from_ else link.through.to
        on = [column_of(said, "l").eq(column_of(own, "x")) for said, own in columns.items()]
        a_line = exp.select("1").from_(table_as(link.through.table, "l")).where(*on)
        carried = list(dict.fromkeys(column_of(own, "x") for own in columns.values()))
        alike = (
            exp.select(exp.alias_(exp.Count(this=exp.Star()), "n"))
            .from_(table_as(one.table, "x"))
            .where(*holding(self._checked.objects[name], "x"), exp.Exists(this=a_line))
            .group_by(*carried)
        )
        most = exp.func("COALESCE", exp.Max(this=exp.column("n")), exp.Literal.number(0))
        return exp.select(exp.Literal.string(step), exp.Literal.string(name), most).from_(
            alike.subquery("alike")
        )

    def _reach(self, name: str) -> exp.Select:
        """An object's documents that count: all, that leave by no route, that reach nobody."""
        key = exp.alias_(column_of(self._flow.objects[name].key, "x"), "document")
        first_links = dict.fromkeys(route[0] for route in self._flow.objects[name].via)
        ways: exp.Expr = exp.Literal.number(0)
        for link in first_links:
            ways = exp.Add(this=ways, expression=self._leaves(link, name, "x"))
        papers = self._of(name, key, exp.alias_(ways, "ways"))
        reaching = all_of(self._reaching(name, [key])).subquery("ways_there")
        reached = exp.select("document").distinct().from_(reaching)
        return (
            exp.select(
                exp.Literal.string(name),
                exp.Count(this=exp.Star()),
                _how_many(self._condition("p.ways = 0")),
                _how_many(self._condition("p.ways > 0 AND g.document IS NULL")),
            )
            .from_(papers.subquery("p"))
            .join(reached.subquery("g"), on="g.document = p.document", join_type="left")
        )

    def _orphans(self, name: str) -> exp.Select:
        """A log's rows, and those that name an object that is not there, counting or not."""
        log = self._flow.logs[name]
        there = exp.select(
            *(
                exp.alias_(column_of(key, "x"), f"far_{n}")
                for n, key in enumerate(log.match.values())
            )
        ).distinct()
        there = there.from_(table_as(self._flow.objects[log.of].table, "x"))
        on = [
            column_of(own, "l").eq(exp.column(f"far_{n}", table="o"))
            for n, own in enumerate(log.match)
        ]
        gone = exp.Is(this=exp.column("far_0", table="o"), expression=exp.Null())
        query = exp.select(
            exp.Literal.string(name), exp.Count(this=exp.Star()), _how_many(gone)
        ).from_(table_as(log.table, "l"))
        query = query.join(there.subquery("o"), on=exp.and_(*on), join_type="left")
        conditions = holding(self._checked.logs[name], "l")
        return query.where(*conditions) if conditions else query

    def _left_out(self, name: str, conditions: Sequence[exp.Expr], place: int) -> exp.Select:
        """A table's rows a condition does not hold for (or is unknown for), of them all."""
        kept = _how_many(exp.and_(*holding(conditions, "x")))
        return exp.select(
            exp.Literal.string(name),
            exp.Literal.number(place),
            exp.Sub(this=exp.Count(this=exp.Star()), expression=kept),
            exp.Count(this=exp.Star()),
        ).from_(table_as(self._flow.objects[name].table, "x"))

    def _unclaimed(self, names: Sequence[str]) -> exp.Select:
        """The rows of a table that count for none of the objects that read it, of them all."""
        everything = exp.Literal.number(1).eq(exp.Literal.number(1))
        claims = [
            exp.paren(exp.and_(*(holding(self._checked.objects[name], "x") or [everything])))
            for name in names
        ]
        rows = exp.Count(this=exp.Star())
        return exp.select(
            exp.Literal.string(names[0]),
            exp.Sub(this=rows.copy(), expression=_how_many(exp.or_(*claims))),
            rows,
        ).from_(table_as(self._flow.objects[names[0]].table, "x"))

    def _condition(self, text: str) -> exp.Expr:
        """A condition of this module's own, its ``:names`` left for the gateway to bind."""
        tree = self._parsed(f"SELECT 1 WHERE {text}").args["where"].this
        for name in list(tree.find_all(exp.Placeholder)):
            name.replace(value_of(name.name))
        return tree


def _how_many(condition: exp.Expr) -> exp.Expr:
    """How many rows a condition holds for: 0, and not NULL, where there is none."""
    return exp.Count(this=exp.case().when(condition, exp.Literal.number(1)))


_HAS_OBJECTS = (
    "SELECT MAX(c.n), v.stage, COUNT(v.id) FROM (SELECT COUNT(*) AS n FROM followed) c "
    "LEFT JOIN visits v ON 1 = 1 GROUP BY v.stage"
)
_COVER = (
    "SELECT COUNT(CASE WHEN n = 0 THEN 1 END) FROM (SELECT f.id, COUNT(v.stage) AS n "
    "FROM followed f LEFT JOIN visits v ON v.id = f.id GROUP BY f.id) c"
)
_ORDER = (
    "SELECT f.stage, COUNT(*), COUNT(*) - COUNT(k.id) FROM firsts f "
    "LEFT JOIN kept k ON k.id = f.id AND k.step = f.step GROUP BY f.stage"
)
_PARTED = "SELECT document, SUM(amount) AS amount FROM documents GROUP BY document"
# In size, whatever the sign, and document by document: a refund that is nobody's must not
# hide a sale that is. A document given out more than once over is not this check's to see.
_NOBODYS = (
    "SELECT COALESCE(SUM(CASE WHEN ABS(COALESCE(p.amount, 0)) < ABS(w.amount) "
    "THEN ABS(w.amount) - ABS(COALESCE(p.amount, 0)) ELSE 0 END), 0), "
    "COALESCE(SUM(ABS(w.amount)), 0) FROM worth w LEFT JOIN parted p ON p.document = w.id"
)
_UNDATED = (
    "SELECT COUNT(*) - COUNT(e.due), COUNT(*) FROM visits v LEFT JOIN earliest e ON e.id = v.id"
)
