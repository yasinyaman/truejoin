"""``/flows``: the certified flows, and the figures of one for one window or for several moments.

A flow is certified by command (``truejoin flow certify``), and only what was certified is
served. The one thing written over HTTP is where a flow is drawn (``PUT`` and ``DELETE
/{name}/layout``), which is display and no part of what was certified. It takes ``admin``
beside all that reading the flow takes, and whatever becomes of it is one event in the trail.

The figures are sums over every row of the tables a flow reads, which no row rule and no
mask can be put into. So every route needs ``read``, and refuses a caller row rules apply
to, whichever table they are on. A caller columns are masked for is refused the flows that
read one of those columns, and served the others: decided at each request, for the caller's
roles, by the labels the database's approved catalog gives now. Where nothing is labelled
such a caller is refused every flow. With authentication off the routes are served in
development only.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, ValidationError
from starlette.requests import ClientDisconnect

from truejoin.adapters.inbound.http.auth import AuthManager, Permission, caller_of
from truejoin.adapters.inbound.http.olap import scope_for
from truejoin.adapters.inbound.http.request_context import request_id_of
from truejoin.application.container import Container
from truejoin.application.flows.reuse import Reusable
from truejoin.application.flows.service import (
    MOST_DAYS_APART,
    MOST_MOMENTS,
    MOST_MONTHS_APART,
    DatabaseUnsaidError,
    FlowAlteredError,
    FlowBusyError,
    FlowDrawingError,
    FlowMisfitError,
    FlowPastlessError,
    FlowRefusedError,
    FlowReplacedError,
    Flows,
    FlowSourceError,
    FlowUnknownError,
    FlowUnsavedError,
    FlowWindowError,
    FlowWithheldError,
    MayRead,
    is_address,
)
from truejoin.domain.flows.figures import FlowFigures, Given, GoalGiven
from truejoin.domain.flows.flow import Flow, View
from truejoin.domain.flows.rules import shown_key
from truejoin.domain.flows.windows import Unit
from truejoin.domain.gateway.errors import DatabaseNotConfiguredError
from truejoin.domain.governance.access import AccessScope
from truejoin.domain.governance.audit import AuditAction, AuditEvent
from truejoin.domain.governance.masking import CatalogMasking
from truejoin.domain.governance.row_policy import PolicyError
from truejoin.ports.flow_store import StoredFlow

#: Seconds a caller told that the server is busy should wait before asking again.
RETRY_AFTER = 5

_STATUS: dict[type[FlowRefusedError], int] = {
    FlowWithheldError: 403,
    FlowUnknownError: 404,
    FlowAlteredError: 409,
    FlowMisfitError: 409,
    FlowPastlessError: 409,
    FlowReplacedError: 409,
    FlowWindowError: 422,
    FlowDrawingError: 422,
    FlowBusyError: 429,
    FlowUnsavedError: 500,
    FlowSourceError: 502,
}

#: The most a body that says where a flow is drawn may be, and the most names in each part of
#: it. Which of them the flow has is the service's to say.
MOST_BYTES = 64 * 1024
MOST_NAMES = 1000

_Positions = Annotated[
    dict[str, tuple[FiniteFloat, FiniteFloat]], Field(default_factory=dict, max_length=MOST_NAMES)
]


class Drawing(BaseModel):
    """Where stages, by their ids, and places, by their names, are to be drawn: ``[x, y]``."""

    model_config = ConfigDict(extra="forbid", strict=True)

    positions: _Positions
    place_positions: _Positions


#: The most characters a database's name has.
LONGEST_NAME = 63
_WHICH = "Which database. Not needed when only one is configured."
Database = Annotated[str | None, Query(max_length=LONGEST_NAME, description=_WHICH)]
#: The same for a route that writes. The framework is not given the length to judge: what it
#: refuses never comes to the route, and would be missing from the trail.
DrawnDatabase = Annotated[
    str | None,
    Query(description=f"{_WHICH} At most {LONGEST_NAME} characters."),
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


def _goal_json(goal: GoalGiven) -> dict[str, Any]:
    return {
        "stage": goal.stage,
        "reached": given_json(goal.reached),
        "waiting": _each(goal.waiting),
    }


def figures_json(figures: FlowFigures) -> dict[str, Any]:
    """The figures as they are answered. ``goal`` is there only where there is one."""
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
        **({"goal": _goal_json(figures.goal)} if figures.goal else {}),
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
    """The definition as its file writes it, each part with the evidence it rests on.

    The rules are all there, those the file leaves at their default too.
    """
    written = flow.model_dump(
        mode="json",
        by_alias=True,
        exclude_defaults=True,
        exclude={"layout", "certification", "name", "title", "dialect", "format"},
    )
    return {**written, "rules": asdict(flow.counted_by)}


def _drawn(flow: Flow) -> dict[str, Any]:
    """Where the stages are drawn, and the places and the pictograms where a flow has any."""
    layout, said = flow.layout, dict[str, Any]()
    said["positions"] = {stage: list(at) for stage, at in layout.positions.items()}
    if layout.place_positions:
        said["place_positions"] = {p: list(at) for p, at in layout.place_positions.items()}
    if layout.icons:
        said["icons"] = dict(layout.icons)
    return said


def _counted_by(stored: StoredFlow) -> dict[str, Any]:
    """The rules a flow is counted by, and where each came from when it was certified:
    ``default``, ``preset <name>`` or ``definition``; null where that was not kept."""
    sources = stored.sources
    return {
        "preset": stored.flow.preset,
        "rules": {
            name: {"value": value, "from": sources[name]}
            for name, value in asdict(stored.flow.counted_by).items()
        },
    }


@dataclass(frozen=True, slots=True)
class _Asked:
    """The database a request is about, and which of its flows the caller may have."""

    name: str
    #: None: every one.
    may_read: MayRead | None


async def _drawing(http: Request) -> Drawing:
    """The body of ``http``, read here and not by the framework: for nobody who may not
    draw, no further than it may be long, and a number JSON has no word for (``NaN``, which
    readers take) is refused like any other body and not a failure of the answer.

    Raises:
        HTTPException: 422, with the place and nothing of the body but its names; 400 when
            the caller went away before its end, which only the trail hears.
    """
    raw = bytearray()
    try:
        async for part in http.stream():
            raw += part
            if len(raw) > MOST_BYTES:
                raise HTTPException(status_code=422, detail=f"The body is over {MOST_BYTES} bytes")
    except ClientDisconnect:
        raise HTTPException(status_code=400, detail="The body did not come to its end") from None
    try:
        return Drawing.model_validate_json(bytes(raw))
    except ValidationError as error:
        first = error.errors(include_url=False, include_context=False, include_input=False)[0]
        place = shown_key(".".join(map(str, first["loc"][:3]))) if first["loc"] else ""
        said = f"{place}: {first['msg']}" if place else first["msg"]
        raise HTTPException(status_code=422, detail=f"The body is no drawing: {said}") from None


def create_flows_router(
    container: Container,
    auth_manager: AuthManager | None,
    app_env: str,
    maskings: Mapping[str, CatalogMasking],
) -> APIRouter:
    """List, look at and read the certified flows, and say where one is drawn; every route
    needs ``read`` and a caller without row rules, and gives no flow that reads what is
    masked for them. The last needs ``admin`` too.

    ``maskings`` is the server's own, by database: it changes in place when a catalog is
    approved or a database comes or goes, so it is asked at each request and never copied.
    """
    enabled = auth_manager is not None and auth_manager.enabled

    def event(http: Request, database: str, **about: Any) -> None:
        """One event of the trail, as the caller's."""
        caller = caller_of(http)
        action: AuditAction = "read" if http.method == "GET" else "update"
        container.audit.record(
            AuditEvent(
                action=action,
                database=database,
                actor=caller.name if caller else None,
                tenant=caller.tenant if caller else None,
                roles=tuple(caller.roles) if caller else (),
                request_id=request_id_of(http),
                **about,
            )
        )

    def record_refused(http: Request, status: int = 403) -> None:
        """What a caller something is withheld from, or who could not draw, asked for. Their words only where they
        are a name: a database there is, and what a flow may be called."""
        named = http.query_params.get("database")
        try:
            database = flows().database(named).name
        except (DatabaseNotConfiguredError, DatabaseUnsaidError, HTTPException):
            database = ""
        asked = http.path_params.get("name", "")
        event(http, database, table="", status=status, flow=asked if is_address(asked) else "")

    def scope_of(http: Request) -> AccessScope:
        return scope_for(caller_of(http), container.settings.settings.masking, maskings)

    def without_row_rules(http: Request) -> None:
        if not enabled and app_env != "development":
            raise HTTPException(
                status_code=409,
                detail="Authentication is off, so anyone could read every flow: turn it on first",
            )
        caller = caller_of(http)
        if enabled and caller is None:  # a path made public: nobody is known, and so not enough
            raise HTTPException(status_code=403, detail="Flows are read by a known caller only")
        if not scope_of(http).policy.is_empty:
            record_refused(http)
            raise HTTPException(
                status_code=403, detail="Flows are not available to a caller with row rules"
            )

    async def asking() -> AsyncIterator[None]:
        """Until the answer is given, nothing is written ahead of whoever may ask."""
        if container.flows is None:
            yield
            return
        with container.flows.ahead.asking():
            yield

    deps = [Depends(auth_manager.require(Permission.READ))] if enabled and auth_manager else []
    deps += [Depends(without_row_rules), Depends(asking)]
    router = APIRouter(prefix="/flows", tags=["Flows"], dependencies=deps)

    def flows() -> Flows:
        if container.flows is None:
            raise HTTPException(status_code=501, detail="This build has no flows.")
        return container.flows

    @asynccontextmanager
    async def asked(http: Request, database: str | None) -> AsyncIterator[_Asked]:
        """The database asked about and what of it the caller may have; what is refused, as
        its status and words, and in the trail when it is for who asks."""
        try:
            name, scope = flows().database(database).name, scope_of(http)

            def may_read(reads: Mapping[str, frozenset[str]]) -> bool:
                return not scope.masked_of(name, reads)

            may_read({})  # where nothing is labelled: refused, whatever is kept
            yield _Asked(name, may_read if scope.masked else None)
        except PolicyError:
            record_refused(http)
            raise HTTPException(
                status_code=403,
                detail="Column masking applies to this caller, and this database has no masking "
                "labels (they come from its approved catalog): which flows read what is masked "
                "is not known",
            ) from None
        except DatabaseNotConfiguredError:
            raise HTTPException(
                status_code=404, detail=f"No database called '{database}'"
            ) from None
        except DatabaseUnsaidError:
            raise HTTPException(
                status_code=422, detail="Say which database the flow is read from: ?database="
            ) from None
        except FlowRefusedError as refused:
            if isinstance(refused, FlowWithheldError):
                record_refused(http)
            raise HTTPException(
                status_code=_STATUS.get(type(refused), 409),
                detail=str(refused),
                headers={"Retry-After": str(RETRY_AFTER)}
                if isinstance(refused, FlowBusyError)
                else None,
            ) from None

    @asynccontextmanager
    async def drawing(http: Request, database: str | None) -> AsyncIterator[_Asked]:
        """As :func:`asked`, for what writes: every refusal is in the trail, with its status."""
        try:
            if database is not None and len(database) > LONGEST_NAME:
                raise HTTPException(
                    status_code=422,
                    detail=f"A database's name has at most {LONGEST_NAME} characters",
                )
            async with asked(http, database) as about:
                yield about
        except HTTPException as refused:
            if refused.status_code != 403:  # that one is there already
                record_refused(http, refused.status_code)
            raise

    def looked_at(database: str, found: Reusable) -> dict[str, Any]:
        """The answer of a look."""
        flow = found.stored.flow
        return {
            "database": database,
            **_about(found),
            "tables": list(flow.tables),
            **_drawn(flow),
            "places": [
                {"name": place, "stages": list(stages)} for place, stages in flow.places.items()
            ],
            "counted_by": _counted_by(found.stored),
            "definition": _definition(flow),
        }

    def drawn(http: Request, database: str, found: Reusable, how: str) -> dict[str, Any]:
        """One event for a change of where a flow is drawn, by name and count, and the answer."""
        flow = found.stored.flow
        event(
            http,
            database,
            table=",".join(flow.tables),
            change=f"flow layout {flow.digest}: {how}",
            flow=flow.name,
        )
        return looked_at(database, found)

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
        One whose tables have changed since is not listed; asked for by name, it says so.
        Nor is one that reads a column masked for the caller."""
        async with asked(http, database) as about:
            found = await flows().fitting(about.name, about.may_read)
        record(http, about.name, [one.stored for one in found], 0)
        return {"database": about.name, "flows": [_about(one) for one in found]}

    @router.get("/{name}", summary="One certified flow: its definition and where it is drawn")
    async def look(http: Request, name: str, database: Database = None) -> dict[str, Any]:
        """The definition with the evidence each part rests on, where every stage is drawn,
        the places its stages are gathered into, in their order (a stage that says none is
        one of its own), where each is drawn (``place_positions``, only when a stage says a
        place), the pictograms (``icons``, only when a stage or a place is given one), the
        tables it reads, the rules it is counted by with where each came from, and how the
        database fits it. No figures."""
        async with asked(http, database) as about:
            found = await flows().look(name, about.name, about.may_read)
        record(http, about.name, [found.stored], 0)
        return looked_at(about.name, found)

    draws = [Depends(auth_manager.require(Permission.ADMIN))] if enabled and auth_manager else []

    @router.put(
        "/{name}/layout",
        dependencies=draws,
        summary="Save where a certified flow is drawn",
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": Drawing.model_json_schema()}},
            }
        },
    )
    async def redraw(http: Request, name: str, database: DrawnDatabase = None) -> dict[str, Any]:
        """Where the stages and the places said are drawn from now on, for everybody; those
        not said stay where they are. Needs ``admin`` beside ``read``. The answer is the
        flow's own, as ``GET /flows/{name}`` gives it.

        This is display: the certification, the digest and the figures stay what they were.
        Refused (422) when nothing is said, for a name the flow does not have, for what is
        not two finite numbers within 100,000 either way, and where a stage that is said
        would lie over another, or a place over another: each takes a cell 240 wide and 120
        high.
        """
        async with drawing(http, database) as about:
            said = await _drawing(http)
            found = await flows().redraw(
                name, about.name, said.positions, said.place_positions, about.may_read
            )
        count = len(said.positions) + len(said.place_positions)
        return drawn(http, about.name, found, f"{count} position{'' if count == 1 else 's'}")

    @router.delete(
        "/{name}/layout", dependencies=draws, summary="Draw a certified flow as it was certified"
    )
    async def undraw(http: Request, name: str, database: DrawnDatabase = None) -> dict[str, Any]:
        """Forgets the positions saved since the flow was certified, for everybody. Needs
        ``admin`` beside ``read``. The answer is the flow's own, as ``GET /flows/{name}`` gives
        it, also when nothing was saved."""
        async with drawing(http, database) as about:
            found = await flows().drawn_as_certified(name, about.name, about.may_read)
        return drawn(http, about.name, found, "as certified")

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
        by: Annotated[
            View, Query(description="By the flow's stages, or the places they are gathered into.")
        ] = "stage",
    ) -> dict[str, Any]:
        """What stands in each stage at ``to``, and what entered, left and moved from
        ``from`` up to ``to``, on the clock the definition says (``clock.day``), or on the
        database's own where it says none.

        With ``by=place`` the same of the definition's places, under the same names: a
        place is entered once, and going between its stages is no move. ``late`` is by
        stage in both, and ``by`` in the answer says which it is.

        Each figure is ``{"value": n}``. One about fewer than ``least`` objects
        (``settings.flows.min_group``) is ``{"value": null, "below": least}``. This is a
        rule of display and not a protection: what is left out can often be worked out from
        the figures beside it. What protects a flow's figures is who may read them.

        A count is about what it counts, a median about the moves behind it, a late share
        about the entries that had a date to be held against, and an amount about the
        objects standing in the stage that have a part in it.

        Where the definition says a ``goal``, and by stage only, ``goal`` has what
        ``reached`` it in the window, which is that stage's ``inflow``, and for each measure
        the amount ``waiting``: what stands at ``to`` in the stages written before it, as one
        figure about the objects behind all of them.

        A flow of today's states has only ``counted`` and ``stock``, as they are now
        whatever the window, and ``without`` says why.
        """
        async with asked(http, database) as about:
            reading = await flows().read(name, about.name, start, end, about.may_read, by)
        record(http, about.name, [reading.stored], reading.figures.count)
        return {
            "database": about.name,
            "name": name,
            "digest": reading.stored.flow.digest,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "by": reading.by,
            **figures_json(reading.figures),
        }

    @router.get("/{name}/history", summary="What stood in a certified flow at several moments")
    async def history(
        http: Request,
        name: str,
        end: Annotated[
            datetime | None,
            Query(
                alias="to",
                description="The last moment. No offset. Without it, now: by the clock the "
                "definition says, or by this server's.",
            ),
        ] = None,
        every: Annotated[
            int | None,
            Query(
                ge=1,
                le=MOST_DAYS_APART,
                description="Whole days, or calendar months, between two moments: at most "
                f"{MOST_DAYS_APART} days or {MOST_MONTHS_APART} months. Without it, 7 days or 1 "
                "month.",
            ),
        ] = None,
        count: Annotated[int, Query(ge=1, le=MOST_MOMENTS, description="How many moments.")] = 8,
        database: Database = None,
        by: Annotated[
            View, Query(description="By the flow's stages, or the places they are gathered into.")
        ] = "stage",
        unit: Annotated[Unit, Query(description="What ``every`` counts.")] = "days",
    ) -> dict[str, Any]:
        """At each of ``count`` moments, ``every`` days or months apart and the last of them
        ``to``, how many objects count and how many stand in each stage; and how many entered
        each since the moment before it. Oldest first, on the clock ``/metrics`` goes by.

        With ``unit=months`` a month is a calendar month counted back from ``to``: the same day
        of the month at the same hour, or the month's last day where it has none. So it is
        ``to`` that decides whether the windows are whole calendar months: they are where it is
        the first of a month at midnight. The month is that clock's. Where the definition says
        none and the database keeps UTC, say, a month begins where UTC's does, which may be
        the business's day before.

        Each moment is what ``/metrics`` gives of that window, in the same shapes: a figure is
        ``{"value": n}``, and one about fewer than ``least`` objects is ``{"value": null,
        "below": least}``, judged by itself at each moment. As there, this is a rule of display
        and not a protection.

        Amounts and what was late have no history, and so what waits before a goal has none;
        what reached it is the ``inflow`` of its stage. A flow of today's states has none at all,
        and is refused with the reason (409).
        """
        async with asked(http, database) as about:
            past = await flows().history(
                name,
                about.name,
                end,
                every=every,
                count=count,
                may_read=about.may_read,
                by=by,
                unit=unit,
            )
        record(http, about.name, [past.stored], past.count)
        return {
            "database": about.name,
            "name": name,
            "digest": past.stored.flow.digest,
            "by": past.by,
            "every": past.every,
            "least": past.least,
            "moments": [
                {
                    "from": moment.start.isoformat(),
                    "to": moment.end.isoformat(),
                    "counted": given_json(moment.counted),
                    "stock": _each(moment.stock),
                    "inflow": _each(moment.inflow),
                }
                for moment in past.moments
            ],
        }

    return router
