"""Publishing a profile as a dashboard, without writing over anyone's work.

The order is the point. Everything that can be known beforehand is settled
before the host is touched: the profile draws the pattern, it is certified,
its checks pass at the source, the connection is of the right kind, and what
the host holds now is what the last publication left. Only then is anything
written; and what was written is asked for its figures, which must be the
source's own.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from functools import partial
from typing import Any

from truejoin.application.dashboards.checker import ProfileChecker
from truejoin.domain.dashboards.checks import CheckReport, within_tolerance
from truejoin.domain.dashboards.grants import grants
from truejoin.domain.dashboards.identity import Identity, output_column
from truejoin.domain.dashboards.pattern import Pattern
from truejoin.domain.dashboards.profile import Profile
from truejoin.domain.dashboards.seal import drift
from truejoin.ports.dashboard_host import (
    DashboardHost,
    DashboardHostError,
    HostDashboard,
    HostDatabase,
    HostState,
    Publication,
    PublicationWriter,
)
from truejoin.ports.database import SqlReader
from truejoin.ports.dataset_sql import DatasetSqlCompiler, TableFacts


class PublishError(RuntimeError):
    """A publication that was not made, or was made and taken back."""


class DriftError(PublishError):
    """The dashboard was changed on the host since it was last published."""

    def __init__(self, slug: str, differences: tuple[str, ...]) -> None:
        self.differences = differences
        super().__init__(
            f"'{slug}' was changed in the BI tool since it was last published: "
            + "; ".join(differences)
            + ". Publish with force to write over it, or as a copy to keep both."
        )


class AccessError(PublishError):
    """The host's database account may not read what the dashboard reads."""

    def __init__(self, reason: str, statements: tuple[str, ...]) -> None:
        self.statements = statements
        super().__init__(
            f"The BI tool could not run the dashboard's queries ({reason}). Nothing was "
            "changed in the BI tool. Its database account needs: " + " ".join(statements)
        )


@dataclass(frozen=True, slots=True)
class PublishPlan:
    """What publishing would do, worked out without writing anything."""

    publication: Publication
    database: HostDatabase
    account: str
    grants: tuple[str, ...]
    creates: bool
    differences: tuple[str, ...]
    removes: tuple[str, ...]
    #: What publishing now would write differently from what the BI tool holds.
    changes: tuple[str, ...]
    checks: CheckReport | None
    #: Where the published dashboard is; None while it is not published.
    url: str | None = None


@dataclass(frozen=True, slots=True)
class PublishReport:
    url: str
    created: bool
    charts: int
    removed: tuple[str, ...]
    dropped: dict[str, tuple[str, ...]]
    #: The totals the BI tool computes, by metric.
    figures: dict[str, Any]
    #: Whether those were compared with the source's own (they then matched).
    compared: bool
    grants: tuple[str, ...] = ()
    warnings: tuple[str, ...] = field(default_factory=tuple)


class Publisher:
    def __init__(
        self,
        compiler: DatasetSqlCompiler,
        writer: PublicationWriter,
        host: DashboardHost,
        checker: ProfileChecker | None = None,
    ) -> None:
        self._compiler = compiler
        self._writer = writer
        self._host = host
        self._checker = checker or ProfileChecker(compiler)

    async def plan(
        self,
        pattern: Pattern,
        profile: Profile,
        *,
        connection: str,
        source: SqlReader | None = None,
        schema: Mapping[str, TableFacts] | None = None,
        lang: str = "en",
        title: str | None = None,
        copy: str = "",
        allow_draft: bool = False,
        accept: frozenset[str] = frozenset(),
        check: bool = True,
    ) -> PublishPlan:
        """Everything short of writing. Raises what ``publish`` would, but for drift.

        ``check`` False only looks: ``source`` is asked what the amounts are counted in,
        without which an unchanged dashboard would read as one to rewrite.

        Raises:
            PublishError: A draft, a failed check, an unknown or unfit connection.
            ProfileError, PatternError, DatasetSqlError: A profile that cannot be drawn.
        """
        if profile.status != "certified" and not allow_draft:
            raise PublishError(
                "The profile is a draft: nobody has certified what it reads. "
                "Certify it, or publish it as a draft on purpose."
            )
        dataset = self._compiler.compile(profile, schema)
        if profile.status == "certified" and profile.certification is not None:
            # What was accepted when certifying is not asked for again.
            accept = accept | frozenset(profile.certification.accepted)

        checks = None
        units: dict[str, str] = {}
        if source is not None and not check:
            units = await self._checker.units(profile, source, schema)
        elif source is not None:
            checks = await self._checker.check(profile, source, schema)
            blocking = checks.blocking(accept)
            if blocking:
                raise PublishError(
                    "The profile does not pass its checks: "
                    + "; ".join(f"{r.name}: {r.message}" for r in blocking)
                )
            units = checks.units

        database = await self._database(connection, profile)
        write = partial(
            self._writer.write, pattern, profile, dataset, database_uuid=database.uuid,
            lang=lang, variant=_variant(profile, copy), units=units,
        )  # fmt: skip
        publication = write(title=title)
        account = await self._host.account(database)
        state = await self._host.state(publication)
        if title is None and state is not None and state.titles.get("dashboard"):
            publication = write(
                title=state.titles["dashboard"]
            )  # not named again: it keeps its name
        return PublishPlan(
            publication=publication,
            database=database,
            account=account,
            grants=grants(profile, account or "<the BI tool's database account>"),
            creates=state is None,
            differences=() if state is None else drift(state.sealed, state.held, state.titles),
            removes=() if state is None else tuple(c.title for c in _orphans(state, publication)),
            changes=()
            if state is None
            else tuple(
                state.titles.get(key, key)
                for key, value in publication.seal.items()
                if state.held.get(key) != value
            ),
            checks=checks,
            url=None if state is None else state.url,
        )

    async def publish(
        self,
        pattern: Pattern,
        profile: Profile,
        *,
        connection: str,
        source: SqlReader | None = None,
        schema: Mapping[str, TableFacts] | None = None,
        lang: str = "en",
        title: str | None = None,
        copy: str = "",
        force: bool = False,
        allow_draft: bool = False,
        accept: frozenset[str] = frozenset(),
    ) -> PublishReport:
        """Publish, or raise having left the host as it was found.

        The publication is tried first as a dashboard of its own, which is
        asked for its figures and then taken away; only when those are right
        is the real one written. A failure leaves what was there as it was.

        Raises:
            DriftError: The dashboard was edited on the host; ``force`` writes over.
            AccessError: The host's account cannot read the tables.
            PublishError: Any other reason not to, or a figure that does not match.
        """
        plan = await self.plan(
            pattern, profile, connection=connection, source=source, schema=schema, lang=lang,
            title=title, copy=copy, allow_draft=allow_draft, accept=accept,
        )  # fmt: skip
        publication = plan.publication
        if plan.differences and not force:
            raise DriftError(publication.slug, plan.differences)

        # A trial first, under an address of its own: the dashboard people use is not
        # replaced by one whose queries the BI tool's account turns out not to be
        # allowed to run, or whose figures are another database's.
        trial = self._writer.write(
            pattern, profile, self._compiler.compile(profile, schema),
            database_uuid=plan.database.uuid, lang=lang,
            title=f"{publication.title} (trial)", variant=f"{_variant(profile, copy)}#trial",
            units=plan.checks.units if plan.checks else None,
        )  # fmt: skip
        left = await self._host.state(trial)
        if left is not None:  # a trial an earlier run could not take away
            await self._host.unpublish(left)
        trial_state = await self._host.publish(trial)
        compared = False
        try:
            try:
                figures = await self._ask_everything(trial_state, trial)
            except DashboardHostError as error:
                raise AccessError(str(error), plan.grants) from None
            if source is not None:
                await self._same_as_source(source, profile, schema, trial, figures)
                compared = True
        finally:
            await self._host.unpublish(trial_state)

        before = await self._host.state(publication)
        state = await self._host.publish(publication)
        orphans = _orphans(before, publication) if before is not None else ()
        await self._host.remove_charts(orphans)

        warnings = [f"{r.name}: {r.message}" for r in plan.checks.warnings] if plan.checks else []
        if profile.status != "certified":
            warnings.append("published from a draft: it is not shown as certified")
        return PublishReport(
            url=state.url,
            created=plan.creates,
            charts=len(publication.queries),
            removed=tuple(c.title for c in orphans),
            dropped=publication.dropped,
            figures=figures,
            compared=compared,
            grants=plan.grants,
            warnings=tuple(warnings),
        )

    async def published(self, asked: Sequence[tuple[Profile, str]]) -> list[HostDashboard | None]:
        """For each profile and connection: its dashboard on the host, if any.

        Two questions to the host, however many are asked about.
        """
        databases = {d.name: d.uuid for d in await self._host.databases()}
        there = {d.uuid: d for d in await self._host.dashboards()}
        return [
            there.get(
                Identity(
                    databases.get(connection, ""),
                    profile.pattern.split("@")[0],
                    profile.fact.table,
                    _variant(profile, ""),
                ).dashboard
            )
            for profile, connection in asked
        ]

    async def unpublish(
        self, pattern: Pattern, profile: Profile, *, connection: str, copy: str = ""
    ) -> bool:
        """Remove the dashboard this profile publishes; False when there is none."""
        database = await self._database(connection, profile)
        publication = self._writer.write(
            pattern, profile, self._compiler.compile(profile), database_uuid=database.uuid,
            variant=_variant(profile, copy),
        )  # fmt: skip
        state = await self._host.state(publication)
        if state is None:
            return False
        await self._host.unpublish(state)
        return True

    # -- inside -----------------------------------------------------------

    async def _database(self, connection: str, profile: Profile) -> HostDatabase:
        databases = await self._host.databases()
        named = [d for d in databases if d.name == connection]
        if not named:
            known = ", ".join(sorted(d.name for d in databases)) or "none"
            raise PublishError(
                f"The BI tool has no connection named '{connection}' (it has: {known})"
            )
        if not self._host.speaks(named[0], profile.dialect):
            raise PublishError(
                f"'{connection}' is a {named[0].backend} connection and the profile was "
                f"written for {profile.dialect}"
            )
        return named[0]

    async def _ask_everything(self, state: HostState, publication: Publication) -> dict[str, Any]:
        (totals,) = await self._host.figures(state, publication.metrics) or ({},)
        for query in publication.queries:
            await self._host.figures(state, query.metrics, query.columns)
        return dict(totals)

    async def _same_as_source(
        self,
        source: SqlReader,
        profile: Profile,
        schema: Mapping[str, TableFacts] | None,
        publication: Publication,
        figures: Mapping[str, Any],
    ) -> None:
        dataset = self._compiler.compile(profile, schema)
        # A metric may be called "rows", which MySQL will not take as a bare alias.
        asked = ", ".join(
            f"{sql} AS {output_column(profile.dialect, name)}"
            for name, sql in publication.metric_sql.items()
        )
        rows = await source.execute_query(f"SELECT {asked} FROM ({dataset.sql}) q")
        own = {str(key).lower(): value for key, value in rows[0].items()}
        apart = [
            f"{name}: the BI tool says {figures.get(name)}, the source says {own.get(name)}"
            for name in publication.metric_sql
            if not within_tolerance(_number(figures.get(name)), _number(own.get(name)))
        ]
        if apart:
            raise PublishError(
                "Nothing was published: the BI tool does not show the source's figures ("
                + "; ".join(apart)
                + "). The BI tool's connection may point at another database than the one checked."
            )


def _variant(profile: Profile, copy: str) -> str:
    """Which of a table's dashboards it is: its plan's name, and a copy's beside it."""
    return "/".join(
        part for part in (profile.plan_name and f"plan:{profile.plan_name}", copy) if part
    )


def _orphans(state: HostState, publication: Publication) -> tuple[Any, ...]:
    """Charts an earlier publication wrote and this one no longer has."""
    return tuple(c for c in state.charts if c.managed and c.uuid not in publication.chart_uuids)


def _number(value: Any) -> Decimal:
    return Decimal(0) if value is None else Decimal(str(value))
