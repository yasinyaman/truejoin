"""What the dashboard commands are built from, for one configuration.

Put together by the composition root, so a command reaches the compiler, the
profile files and Superset through this object and never names an adapter.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from truejoin.application.dashboards.checker import ProfileChecker
from truejoin.application.dashboards.publishing import Publisher
from truejoin.application.dashboards.reuse import fingerprint_here
from truejoin.domain.dashboards.grants import tables_read
from truejoin.domain.dashboards.pattern import Pattern
from truejoin.domain.dashboards.plan import planned
from truejoin.domain.dashboards.profile import Profile, ProfileError
from truejoin.domain.dashboards.questions import Answered
from truejoin.ports.dashboard_host import DashboardHost, PublicationWriter
from truejoin.ports.database import DatabaseGateway
from truejoin.ports.dataset_sql import DatasetSqlCompiler, TableFacts
from truejoin.ports.profile_store import ProfileStore, StoredProfile
from truejoin.ports.table_profiler import TableProfiler

#: A configured database's ``type``, as the dialect a profile is written in.
DIALECT_OF = {
    "postgresql": "postgres",
    "postgres": "postgres",
    "mysql": "mysql",
    "mariadb": "mysql",
    "mssql": "tsql",
    "sqlserver": "tsql",
    "oracle": "oracle",
}


async def facts_of(gateway: DatabaseGateway, tables: Iterable[str]) -> dict[str, TableFacts]:
    """What the database's catalog says of each of ``tables``; one it does not have is left out."""
    there = set(await gateway.get_tables())
    facts: dict[str, TableFacts] = {}
    for table in tables:
        if table not in there:
            continue
        schema = await gateway.get_table_schema(table)
        key = schema.get("primary_key")
        facts[table] = TableFacts(
            columns=frozenset(column["name"] for column in schema.get("columns", [])),
            primary_key=(key,) if isinstance(key, str) else tuple(key or ()),
        )
    return facts


class DashboardsNotConfiguredError(RuntimeError):
    """A command that needs Superset, in a configuration that names none."""


@dataclass(frozen=True)
class Dashboards:
    compiler: DatasetSqlCompiler
    writer: PublicationWriter
    patterns: Mapping[str, Pattern]
    read_profile: Callable[[str, str], Profile]
    write_profile: Callable[[Profile], str]
    #: Opens the BI tool, and closes it. None = ``superset.url`` is not set.
    host_factory: Callable[[], AbstractAsyncContextManager[DashboardHost]] | None = None
    #: The connection in the BI tool that reads a database configured here.
    connection_for: Callable[[str], str] = lambda name: name
    #: Profiles the tables of a connected database (its type, its name and its
    #: options say how). None = this build cannot discover.
    profiler_for: Callable[[DatabaseGateway, Any], TableProfiler] | None = None
    #: Certified profiles, kept to be recognised again. None = nothing is kept,
    #: and a profile certified anywhere is taken at its word.
    store: ProfileStore | None = None

    def certified_here(self, profile: Profile) -> bool:
        """Whether ``profile`` is certified, and by this installation.

        A certification travels with its file. With a store, only what was
        certified here counts: a file from elsewhere is a draft until someone
        here certifies it.
        """
        if profile.status != "certified":
            return False
        if self.store is None:
            return True
        return any(kept.profile.definition == profile.definition for kept in self.store.all())

    async def keep(
        self,
        profile: Profile,
        profiler: TableProfiler,
        now: datetime,
        answers: Sequence[Answered] = (),
        replaces: StoredProfile | None = None,
    ) -> StoredProfile | None:
        """Keep a profile just certified, with this database's fingerprint; None without a store.

        ``replaces`` is the kept profile this one was changed from: it goes when both are
        the same dashboard, and stays when this one has another name or table.
        """
        if self.store is None:
            return None
        here = await fingerprint_here(self.compiler, profiler, profile)
        if here is None:
            return None
        stored = self.store.save(profile, here, now, answers)
        if replaces is not None and replaces.name != stored.name:
            was = replaces.profile
            if (was.fact.table, was.plan_name) == (profile.fact.table, profile.plan_name):
                self.store.remove(replaces.name)
        return stored

    async def changed_since_certified(
        self, profile: Profile, gateway: DatabaseGateway, config: Any
    ) -> bool:
        """Whether a column the certified ``profile`` reads is not what it was then.

        A column that changed its kind (a date that became text) can still run
        and mean something else. The fingerprint kept with the certification
        says what the tables were; what they are is read from the catalog now.
        False where nothing was kept to compare with.
        """
        if self.store is None or self.profiler_for is None or profile.status != "certified":
            return False
        kept = next(
            (k for k in self.store.all() if k.profile.definition == profile.definition), None
        )
        if kept is None:
            return False
        here = await fingerprint_here(self.compiler, self.profiler_for(gateway, config), profile)
        return kept.fingerprint.against(here) == "none"

    def dialect_of(self, database_type: str) -> str:
        """The dialect a profile for a database of this type is written in.

        Raises:
            ProfileError: For a type no profile can be written for.
        """
        dialect = DIALECT_OF.get(database_type.lower())
        if dialect is None:
            raise ProfileError(f"no profile can be written for a '{database_type}' database yet")
        return dialect

    def pattern_of(self, profile: Profile) -> Pattern:
        """The pattern ``profile`` was made for, with the charts its plan asks for.

        Raises:
            ProfileError: When this build has no such pattern, or another version of it.
            PatternError: When the plan names what the pattern has not.
        """
        for pattern in self.patterns.values():
            if pattern.ref == profile.pattern:
                titles = {name: role.title for name, role in profile.roles.items()}
                return planned(pattern, profile.plan, titles)
        known = ", ".join(sorted(p.ref for p in self.patterns.values()))
        raise ProfileError(f"the profile was made for {profile.pattern}; this build has: {known}")

    def fits(self, profile: Profile, database_type: str) -> None:
        """Refuse a profile written for another kind of database.

        Raises:
            ProfileError: When the dialects differ.
        """
        dialect = DIALECT_OF.get(database_type.lower())
        if dialect != profile.dialect:
            raise ProfileError(
                f"the profile is written for {profile.dialect} and the database is {database_type}"
            )

    async def facts(self, gateway: DatabaseGateway, profile: Profile) -> dict[str, TableFacts]:
        """What the database's catalog says of each table the profile names.

        A table the database does not have is left out, so that compiling
        refuses it by name.
        """
        return await facts_of(gateway, tables_read(profile))

    def checker(self) -> ProfileChecker:
        return ProfileChecker(self.compiler)

    @asynccontextmanager
    async def open_publisher(self) -> AsyncIterator[Publisher]:
        """A publisher on the configured BI tool, closed on the way out.

        Raises:
            DashboardsNotConfiguredError: When no BI tool is configured.
        """
        if self.host_factory is None:
            raise DashboardsNotConfiguredError(
                "No Superset is configured: set superset.url, superset.username and "
                "superset.password in the configuration file."
            )
        async with self.host_factory() as host:
            yield Publisher(self.compiler, self.writer, host, self.checker())
