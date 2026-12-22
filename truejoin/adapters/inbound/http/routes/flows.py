"""``/flows``: the certified flows, and the figures of one for one window.

These routes read; nothing is written over HTTP. A flow is certified by command
(``truejoin flow certify``), and only what was certified is served.

The figures are sums over every row of the tables a flow reads, which no row rule and no
mask can be put into. So every route needs ``read`` and a caller nothing is withheld from,
whichever table it is withheld on, as ``/dashboards`` does; and with authentication off
they are served in development only.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from truejoin.adapters.inbound.http.auth import AuthManager, Permission, caller_of
from truejoin.adapters.inbound.http.olap import scope_for
from truejoin.adapters.inbound.http.request_context import request_id_of
from truejoin.application.container import Container
from truejoin.application.flows.reuse import Reusable
from truejoin.application.flows.service import (
    DatabaseUnsaidError,
    FlowAlteredError,
    FlowBusyError,
    FlowMisfitError,
    FlowRefusedError,
    Flows,
    FlowSourceError,
    FlowUnknownError,
    FlowWindowError,
    is_address,
)
from truejoin.domain.flows.figures import FlowFigures, Given
from truejoin.domain.flows.flow import Flow
from truejoin.domain.gateway.errors import DatabaseNotConfiguredError
from truejoin.domain.governance.audit import AuditEvent
from truejoin.ports.flow_store import StoredFlow

#: Seconds a caller told that the server is busy should wait before asking again.
RETRY_AFTER = 5

_STATUS: dict[type[FlowRefusedError], int] = {
    FlowUnknownError: 404,
    FlowAlteredError: 409,
    FlowMisfitError: 409,
    FlowWindowError: 422,
    FlowBusyError: 429,
    FlowSourceError: 502,
}

Database = Annotated[
    str | None,
    Query(max_length=63, description="Which database. Not needed when only one is configured."),
]


def _number(value: Decimal | None) -> int | float | None:
    if value is None:
        return None
    return int(value) if value == value.to_integral_value() else float(value)


def given_json(figure: Given) -> dict[str, Any]:
    """``{"value": 7}``; or, for one about too few, no number and the least it is below."""
    if figure.below is not None:
        return {"value": None, "below": figure.below}
    return {"value": _number(figure.value)}


def _each(figures: Mapping[str, Given]) -> dict[str, Any]:
    return {name: given_json(figure) for name, figure in figures.items()}


def figures_json(figures: FlowFigures) -> dict[str, Any]:
    return {
        "least": figures.least,
        "counted": given_json(figures.counted),
        "stock": _each(figures.stock),
        "inflow": _each(figures.inflow),
        "outflow": _each(figures.outflow),
        "transitions": [
            {
                "from": start,
                "to": end,
                "objects": given_json(made),
                "median_days": given_json(figures.days[start, end]),
            }
            for (start, end), made in figures.transitions.items()
        ],
        "measures": {
            name: {
                "amount": _each(by_stage),
                "undated": given_json(figures.undated[name]) if name in figures.undated else None,
            }
            for name, by_stage in figures.amounts.items()
        },
        "late": {
            stage: {
                "share": given_json(late.share),
                "judged": given_json(late.judged),
                "undated": given_json(late.undated),
            }
            for stage, late in figures.late.items()
        },
        "without": figures.without,
    }


def _about(found: Reusable) -> dict[str, Any]:
    """What a flow is called and how it stands, in the list and on its own."""
    flow, certification = found.stored.flow, found.stored.flow.certification
    assert certification is not None  # noqa: S101 - only certified flows are kept
    return {
        "name": flow.name,
        "title": flow.title.texts,
        "dialect": flow.dialect,
        "digest": flow.digest,
        "fit": found.match,
        "certified": {
            "by": certification.by,
            "at": certification.at.isoformat(),
            "accepted": list(certification.accepted),
        },
    }


def _definition(flow: Flow) -> dict[str, Any]:
    """The definition as its file writes it, each part with the evidence it rests on."""
    return flow.model_dump(
        mode="json",
        by_alias=True,
        exclude_defaults=True,
        exclude={"layout", "certification", "name", "title", "dialect", "format"},
    )


def create_flows_router(
    container: Container, auth_manager: AuthManager | None, app_env: str
) -> APIRouter:
    """List, look at and read the certified flows; every route needs ``read`` and a
    caller without row rules or masked columns."""
    enabled = auth_manager is not None and auth_manager.enabled

    def event(http: Request, database: str, **about: Any) -> None:
        """One event of the trail, as the caller's."""
        caller = caller_of(http)
        container.audit.record(
            AuditEvent(
                action="read",
                database=database,
                actor=caller.name if caller else None,
                tenant=caller.tenant if caller else None,
                roles=tuple(caller.roles) if caller else (),
                request_id=request_id_of(http),
                **about,
            )
        )

    def record_refused(http: Request) -> None:
        """What a restricted caller asked for. Their words only where they are a name: a
        database there is, and what a flow may be called."""
        named = http.query_params.get("database")
        try:
            database = flows().database(named).name
        except (DatabaseNotConfiguredError, DatabaseUnsaidError, HTTPException):
            database = ""
        asked = http.path_params.get("name", "")
        event(http, database, table="", status=403, flow=asked if is_address(asked) else "")

    def unrestricted(http: Request) -> None:
        if not enabled and app_env != "development":
            raise HTTPException(
                status_code=409,
                detail="Authentication is off, so anyone could read every flow: turn it on first",
            )
        caller = caller_of(http)
        if enabled and caller is None:  # a path made public: nobody is known, and so not enough
            raise HTTPException(status_code=403, detail="Flows are read by a known caller only")
        if scope_for(caller, container.settings.settings.masking, {}).is_restricted:
            record_refused(http)
            raise HTTPException(
                status_code=403,
                detail="Flows are not available to a caller with row rules or masked columns",
            )

    deps = [Depends(auth_manager.require(Permission.READ))] if enabled and auth_manager else []
    deps.append(Depends(unrestricted))
    router = APIRouter(prefix="/flows", tags=["Flows"], dependencies=deps)

    def flows() -> Flows:
        if container.flows is None:
            raise HTTPException(status_code=501, detail="This build has no flows.")
        return container.flows

    @asynccontextmanager
    async def asked(database: str | None) -> AsyncIterator[str]:
        """The name of the database asked about; what is refused, as its status and words."""
        try:
            yield flows().database(database).name
        except DatabaseNotConfiguredError:
            raise HTTPException(
                status_code=404, detail=f"No database called '{database}'"
            ) from None
        except DatabaseUnsaidError:
            raise HTTPException(
                status_code=422, detail="Say which database the flow is read from: ?database="
            ) from None
        except FlowRefusedError as refused:
            raise HTTPException(
                status_code=_STATUS.get(type(refused), 409),
                detail=str(refused),
                headers={"Retry-After": str(RETRY_AFTER)}
                if isinstance(refused, FlowBusyError)
                else None,
            ) from None

    def record(http: Request, database: str, read: list[StoredFlow], figures: int) -> None:
        """One event for a read: names, and how many figures were given or held back."""
        tables = dict.fromkeys(table for stored in read for table in stored.flow.tables)
        event(
            http,
            database,
            table=",".join(tables),
            row_count=figures,
            flow=",".join(stored.flow.name for stored in read),
        )

    @router.get("", summary="The certified flows that fit the database")
    async def certified(http: Request, database: Database = None) -> dict[str, Any]:
        """Each with its certification, and how the database fits it: ``exact``, or
        ``compatible`` when the tables it reads have grown by what it does not read.
        One whose tables have changed since is not listed; asked for by name, it says so."""
        async with asked(database) as name:
            found = await flows().fitting(name)
        record(http, name, [one.stored for one in found], 0)
        return {"database": name, "flows": [_about(one) for one in found]}

    @router.get("/{name}", summary="One certified flow: its definition and where it is drawn")
    async def look(http: Request, name: str, database: Database = None) -> dict[str, Any]:
        """The definition with the evidence each part rests on, a place for every stage,
        the tables it reads, and how the database fits it. No figures."""
        async with asked(database) as where:
            found = await flows().look(name, where)
        record(http, where, [found.stored], 0)
        flow = found.stored.flow
        return {
            "database": where,
            **_about(found),
            "tables": list(flow.tables),
            "positions": {stage: list(at) for stage, at in flow.layout.positions.items()},
            "definition": _definition(flow),
        }

    @router.get("/{name}/metrics", summary="A certified flow's figures for one window")
    async def metrics(
        http: Request,
        name: str,
        start: Annotated[
            datetime, Query(alias="from", description="The window's start: in it. No offset.")
        ],
        end: Annotated[
            datetime, Query(alias="to", description="The window's end: not in it. No offset.")
        ],
        database: Database = None,
    ) -> dict[str, Any]:
        """What stands in each stage at ``to``, and what entered, left and moved from
        ``from`` up to ``to``, on the database's own clock.

        Each figure is ``{"value": n}``. One about fewer than ``least`` objects
        (``settings.flows.min_group``) is ``{"value": null, "below": least}``. This is a
        rule of display and not a protection: what is left out can often be worked out from
        the figures beside it. What protects a flow's figures is who may read them.

        A count is about what it counts, a median about the moves behind it, a late share
        about the entries that had a date to be held against, and an amount about the
        objects standing in the stage that have a part in it.

        A flow of today's states has only ``counted`` and ``stock``, as they are now
        whatever the window, and ``without`` says why.
        """
        async with asked(database) as where:
            reading = await flows().read(name, where, start, end)
        record(http, where, [reading.stored], reading.figures.count)
        return {
            "database": where,
            "name": name,
            "digest": reading.stored.flow.digest,
            "from": start.isoformat(),
            "to": end.isoformat(),
            **figures_json(reading.figures),
        }

    return router
