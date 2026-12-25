"""Port: the BI tool a dashboard is published to.

What goes over this port is a publication worked out beforehand; the host
stores it and is then asked what it holds and what its queries return,
because a host's "OK" has been seen to mean nothing was written.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from truejoin.domain.dashboards.pattern import Pattern
from truejoin.domain.dashboards.profile import Profile
from truejoin.ports.dataset_sql import CompiledDataset


class DashboardHostError(RuntimeError):
    """The host refused, was unreachable, or answered something else than asked."""


@dataclass(frozen=True, slots=True)
class HostDatabase:
    """A database connection the host already has."""

    id: int
    name: str
    uuid: str
    backend: str


@dataclass(frozen=True, slots=True)
class ChartQuery:
    """What a chart asks its dataset: enough to run it without the page."""

    chart: str
    title: str
    metrics: tuple[str, ...]
    columns: tuple[str, ...] = ()
    row_limit: int | None = None


@dataclass(frozen=True, slots=True)
class Publication:
    """One dashboard ready to send: its files, and what to check afterwards."""

    slug: str
    title: str
    dashboard_uuid: str
    dataset_uuid: str
    dataset_name: str
    files: dict[str, dict[str, Any]]
    queries: tuple[ChartQuery, ...]
    metrics: tuple[str, ...]
    #: Each metric as SQL over the dataset's columns, to ask the source the same.
    metric_sql: dict[str, str] = field(default_factory=dict)
    #: Charts the pattern has and this profile cannot draw, with the roles lacking.
    dropped: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: One hash per object written (see ``domain.dashboards.seal``).
    seal: dict[str, str] = field(default_factory=dict)

    @property
    def chart_uuids(self) -> frozenset[str]:
        return frozenset(
            str(content["uuid"])
            for name, content in self.files.items()
            if name.startswith("charts/")
        )


@dataclass(frozen=True, slots=True)
class HostChart:
    id: int
    uuid: str
    title: str
    #: Written by a publication (as against added on the host by a person).
    managed: bool


@dataclass(frozen=True, slots=True)
class HostState:
    """What the host holds now under a publication's address."""

    dashboard_id: int
    dataset_id: int
    database_id: int
    url: str
    charts: tuple[HostChart, ...]
    #: The seal the last publication left, if it is still there.
    sealed: dict[str, str] | None
    #: The same hashes, of what is held now.
    held: dict[str, str]
    #: What to call each object when saying it changed.
    titles: dict[str, str]


@dataclass(frozen=True, slots=True)
class HostDashboard:
    """A published dashboard as the host lists it."""

    uuid: str
    title: str
    url: str


class PublicationWriter(Protocol):
    def write(
        self,
        pattern: Pattern,
        profile: Profile,
        dataset: CompiledDataset,
        *,
        database_uuid: str,
        lang: str = "en",
        title: str | None = None,
        variant: str = "",
        units: Mapping[str, str] | None = None,
    ) -> Publication:
        """Everything the host is to hold for ``profile`` drawn as ``pattern``; ``units``
        says what a measure is counted in here (a currency), where one unit is."""
        ...


class DashboardHost(Protocol):
    async def databases(self) -> list[HostDatabase]:
        """The connections the host has, to publish against one of them."""
        ...

    def speaks(self, database: HostDatabase, dialect: str) -> bool:
        """Whether ``database`` is of the kind a profile in ``dialect`` was written for."""
        ...

    async def account(self, database: HostDatabase) -> str:
        """The database account the host reads ``database`` with; "" when it will not say."""
        ...

    async def dashboards(self) -> list[HostDashboard]:
        """The dashboards publications wrote, those the host's account may see."""
        ...

    async def state(self, publication: Publication) -> HostState | None:
        """What the host holds under the publication's address; None when nothing.

        Raises:
            DashboardHostError: If the address is taken by another dashboard.
        """
        ...

    async def publish(self, publication: Publication) -> HostState:
        """Store ``publication`` and read it back.

        Raises:
            DashboardHostError: If the host did not take it, or what it holds
                afterwards is not what was sent.
        """
        ...

    async def figures(
        self, state: HostState, metrics: tuple[str, ...], columns: tuple[str, ...] = ()
    ) -> list[dict[str, Any]]:
        """Run one query on the published dataset, as a chart would."""
        ...

    async def remove_charts(self, charts: tuple[HostChart, ...]) -> None:
        """Delete charts a newer publication no longer has."""
        ...

    async def unpublish(self, state: HostState) -> None:
        """Delete the dashboard, the charts publications wrote and the dataset."""
        ...
