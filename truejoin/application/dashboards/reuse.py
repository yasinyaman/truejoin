"""Recognising a database a profile was certified on, so its questions are not asked twice."""

from __future__ import annotations

from dataclasses import dataclass

from truejoin.domain.dashboards.fingerprint import Fingerprint, Match, fingerprint_of
from truejoin.domain.dashboards.profile import Profile
from truejoin.ports.dataset_sql import DatasetSqlCompiler, DatasetSqlError
from truejoin.ports.profile_store import ProfileStore, StoredProfile
from truejoin.ports.table_profiler import TableProfileError, TableProfiler


@dataclass(frozen=True, slots=True)
class Reusable:
    stored: StoredProfile
    #: "exact": the tables it reads are the same in every column. "compatible":
    #: every column it reads is there with the same kind, and something else differs.
    match: Match


async def fingerprint_here(
    compiler: DatasetSqlCompiler, profiler: TableProfiler, profile: Profile
) -> Fingerprint | None:
    """The fingerprint of the connected database for ``profile``; None when it does not fit.

    Reads the catalog only: no row is looked at.
    """
    try:
        touched = compiler.compile(profile).touched
    except DatasetSqlError:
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
    store: ProfileStore,
    compiler: DatasetSqlCompiler,
    profiler: TableProfiler,
    dialect: str,
    pattern_ref: str,
) -> list[Reusable]:
    """Stored profiles that fit the connected database, exact matches first, then newest."""
    found = []
    for stored in store.all():
        if stored.profile.dialect != dialect or stored.profile.pattern != pattern_ref:
            continue
        here = await fingerprint_here(compiler, profiler, stored.profile)
        match = stored.fingerprint.against(here)
        if match != "none":
            found.append(Reusable(stored, match))
    return sorted(found, key=lambda r: r.match != "exact")
