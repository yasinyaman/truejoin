"""Port: the BI tool a dashboard is published to.

What goes over this port is a publication worked out beforehand; the host
stores it and is then asked what it stored and what its queries return,
because a host's "OK" has been seen to mean nothing was written.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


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
    #: Charts the pattern has and this profile cannot draw, with the roles lacking.
    dropped: dict[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Published:
    """What the host says it holds after a publication."""

    dashboard_id: int
    dataset_id: int
    url: str
    chart_uuids: frozenset[str]
    dataset_sql: str
    database_id: int


class DashboardHost(Protocol):
    async def databases(self) -> list[HostDatabase]:
        """The connections the host has, to publish against one of them."""
        ...

    async def publish(self, publication: Publication) -> Published:
        """Store ``publication`` and read it back.

        Raises:
            DashboardHostError: If the host did not take it, or what it holds
                afterwards is not what was sent.
        """
        ...

    async def figures(
        self, published: Published, metrics: tuple[str, ...], columns: tuple[str, ...] = ()
    ) -> list[dict[str, Any]]:
        """Run one query on the published dataset, as a chart would."""
        ...
