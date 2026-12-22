"""Port: the SELECTs a flow's figures are read with, in its source database's own SQL.

A flow says where the objects of one database stand; its figures are worked
out where the rows are, each by one aggregate SELECT that returns a row for
each stage or move and no row of the database's own. The compiler is also
where a flow's expressions, written outside this process, are held to what a
flow may say.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol

from truejoin.domain.flows.flow import Flow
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
#:   stage at a moment (``stage``, ``amount``);
#: - ``days``: the median days between entering one stage and the next, over
#:   every such move there is (``from_stage``, ``to_stage``, ``days``);
#: - ``late``: the share of the entries into one stage that came after its
#:   date (``late_share``; no value where nothing entered).
#:
#: A stage or a move with nothing in it may have no row.
Figure = Literal[
    "counted", "stock", "inflow", "outflow", "transitions", "amount", "days", "late"
]  # fmt: skip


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

    def bind(self, moments: Mapping[str, datetime] | None = None) -> dict[str, Any]:
        """Every value the statement names, to run it with.

        Raises:
            FlowSqlError: When ``moments`` are not the ones it takes.
        """
        given = moments or {}
        if set(given) != set(self.moments):
            wanted = ", ".join(self.moments) or "no moment"
            raise FlowSqlError(f"it takes {wanted}, not {', '.join(given) or 'none'}")
        return {**self.values, **given}


@dataclass(frozen=True, slots=True)
class CompiledFlow:
    """A flow's figures as SELECTs, by figure and by what it is of.

    ``amount`` is of a measure and ``late`` of a stage; the others are of the
    whole flow (``None``).
    """

    queries: Mapping[tuple[Figure, str | None], FlowQuery]
    #: Why the figures it does not have cannot be had, where there is a reason.
    without: str = ""
    #: Every column the definition names, by table: what it needs a database to have.
    touched: Mapping[str, frozenset[str]] = field(default_factory=dict)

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
    def compile(self, flow: Flow, schema: Mapping[str, TableFacts] | None = None) -> CompiledFlow:
        """Write the figures of ``flow`` as SELECTs in its own dialect.

        With ``schema`` (table name to facts), every table and column the
        flow names must be in it.

        Raises:
            FlowSqlError: For an expression that is more than a scalar over
                its own table, or a name the schema lacks.
        """
        ...
