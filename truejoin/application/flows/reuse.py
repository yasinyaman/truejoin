"""Recognising a database a flow was certified on, by what the flow reads of it."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from truejoin.application.flows.statements import Statements
from truejoin.domain.dashboards.fingerprint import Fingerprint, Match, fingerprint_of
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import FlowSqlError
from truejoin.ports.flow_store import StoredFlow
from truejoin.ports.table_profiler import TableProfileError, TableProfiler


@dataclass(frozen=True, slots=True)
class Reusable:
    stored: StoredFlow
    #: "exact": the tables it reads are the same in every column. "compatible":
    #: every column it reads is there with the same kind, and something else differs.
    match: Match


async def fingerprint_here(
    statements: Statements, profiler: TableProfiler, flow: Flow
) -> Fingerprint | None:
    """The fingerprint of the connected database for ``flow``; None when it does not fit.

    Every column the definition names is in it, those a share, a unit or a date
    is read from too. Reads the catalog only: no row is looked at.
    """
    try:
        touched = (await statements.of(flow)).touched
    except FlowSqlError:
        return None
    present = await profiler.tables()
    kinds: dict[str, dict[str, str]] = {}
    for table in touched:
        if table not in present:
            return None
        try:
            outline = await profiler.outline(table)
        except TableProfileError:
            return None
        kinds[table] = {column.name: column.kind for column in outline.columns}
    return fingerprint_of(touched, kinds)


async def reusable_here(
    kept: Iterable[StoredFlow], statements: Statements, profiler: TableProfiler, dialect: str
) -> list[Reusable]:
    """Those of ``kept`` that fit the connected database, exact matches first, then newest."""
    found = []
    for stored in kept:
        if stored.flow.dialect != dialect:
            continue
        here = await fingerprint_here(statements, profiler, stored.flow)
        match = stored.fingerprint.against(here)
        if match != "none":
            found.append(Reusable(stored, match))
    return sorted(found, key=lambda r: r.match != "exact")
