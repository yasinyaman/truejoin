"""``/dashboards``: find a dashboard in a database, certify it and publish it to Superset.

The console's way to what ``truejoin dashboard auto`` and ``publish`` do. The
server keeps no conversation: the console sends every answer given so far,
and the walk is taken again from the start up to the next question
(``application/dashboards/auto.py``). Each answer names the question it
answers, how many choices it had and what the picked ones said, so an answer is
never applied to a different question, or to another choice that took its
place, when the data changed between two steps. Certifying names the digest of
the profile that was shown.

Every route needs ``admin`` and a caller nothing is withheld from: the walk
reads every row, and what Superset then shows is read by Superset's own
database account, not through this server's row rules, masks or audit.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from truejoin.adapters.inbound.http.auth import AuthManager, Permission, caller_of
from truejoin.adapters.inbound.http.olap import scope_for
from truejoin.adapters.inbound.http.request_context import request_id_of
from truejoin.application.container import Container
from truejoin.application.dashboards.auto import (
    Discovery,
    DiscoveryError,
    Resumed,
    discover,
    with_need,
)
from truejoin.application.dashboards.discovery import Survey
from truejoin.application.dashboards.drafting import DIMENSIONS, DraftError
from truejoin.application.dashboards.matching import (
    MAX_PART,
    MAX_PARTS,
    MAX_TEXT,
    MatchError,
    match,
)
from truejoin.application.dashboards.menu import borne_out
from truejoin.application.dashboards.preview import Preview, preview
from truejoin.application.dashboards.publishing import DriftError, PublishError, PublishPlan
from truejoin.application.dashboards.reuse import reusable_here
from truejoin.application.dashboards.service import (
    DIALECT_OF,
    Dashboards,
    DashboardsNotConfiguredError,
)
from truejoin.domain.dashboards.checks import CheckReport
from truejoin.domain.dashboards.pattern import PatternError
from truejoin.domain.dashboards.plan import MAX_CHARTS
from truejoin.domain.dashboards.profile import Profile, ProfileError
from truejoin.domain.dashboards.questions import Question, Unanswered
from truejoin.domain.gateway.errors import DatabaseNotConfiguredError
from truejoin.domain.governance.audit import AuditAction, AuditEvent
from truejoin.ports.dashboard_host import DashboardHostError
from truejoin.ports.database import DatabaseGateway
from truejoin.ports.dataset_sql import DatasetSqlError
from truejoin.ports.profile_store import ProfileStoreError, StoredProfile
from truejoin.ports.table_profiler import TableProfileError, TableProfiler

#: What the walk, a profile or Superset may refuse with: said in one line, as 422.
REFUSALS = (
    DashboardHostError,
    DashboardsNotConfiguredError,
    DatasetSqlError,
    DiscoveryError,
    DraftError,
    MatchError,
    PatternError,
    ProfileError,
    ProfileStoreError,
    PublishError,
    TableProfileError,
)
CHANGED = (
    "The database answered differently from the last step (its data or tables changed). "
    "Start again."
)


class OpenPart(BaseModel):
    """A part of what the person wrote that the dashboard does not show, and why."""

    part: str = Field("", max_length=MAX_PART)
    why: Literal["", "not_in_database", "excluded_rows", "other_table", "calculation"] = ""
    define: str = Field("", max_length=MAX_PART)


class Answer(BaseModel):
    """One answer: the question it is for, how many choices it had, what was picked
    (positions) and what those choices said."""

    about: str = Field(..., max_length=200)
    choices: int = Field(..., ge=0, le=10_000)
    picked: list[int] = Field(default_factory=list, max_length=10_000)
    labels: list[str] = Field(default_factory=list, max_length=10_000)
    #: With the menu's answer: what the person wrote they need, and what of it is open.
    need: str = Field("", max_length=MAX_TEXT)
    unanswered: list[OpenPart] = Field(default_factory=list, max_length=MAX_PARTS)


class DiscoverRequest(BaseModel):
    database: str = Field(..., max_length=63)
    table: str | None = Field(None, max_length=255)
    answers: list[Answer] = Field(default_factory=list, max_length=200)
    #: The kept profile being changed: the walk starts from its answers. Sent with the
    #: first step only; the answers it was given come back in ``asked``.
    change: str | None = Field(None, max_length=255)


class MatchRequest(DiscoverRequest):
    """Every answer up to the menu, and what the dashboard should tell in one's own words."""

    text: str = Field(..., min_length=1, max_length=MAX_TEXT)


class CertifyRequest(DiscoverRequest):
    digest: str = Field(..., max_length=100)
    #: What the dashboard is called: tells it from another over the same table.
    name: str = Field("", max_length=60)
    #: The kept profile this one was changed from: gone once this one is kept, unless
    #: this one has another name.
    replaces: str | None = Field(None, max_length=255)


class ProfileRequest(BaseModel):
    """A kept profile, and the database it is published from."""

    name: str = Field(..., max_length=255)
    database: str = Field(..., max_length=63)


class PublishRequest(ProfileRequest):
    title: str | None = Field(None, max_length=255)
    force: bool = False


class _Needed(Exception):  # noqa: N818 - not an error: the walk stops at a question
    def __init__(self, question: Question) -> None:
        self.question = question


class _Replay:
    """Answers the walk's questions from what the console sent, in order."""

    def __init__(self, answers: list[Answer], resumed: Resumed | None = None) -> None:
        self._answers = answers
        self._resumed = resumed
        self.asked: list[dict[str, Any]] = []

    async def __call__(self, question: Question) -> list[int]:
        if self._resumed is not None:
            again = self._resumed.picked(question)
            if again is None:
                raise _Needed(question)
            self.asked.append({"question": question_json(question), "picked": again})
            return again
        if len(self.asked) >= len(self._answers):
            raise _Needed(question)
        answer = self._answers[len(self.asked)]
        if answer.about != question.about or answer.choices != len(question.choices):
            raise HTTPException(status_code=409, detail=CHANGED)
        picked = sorted(set(answer.picked))
        if any(not 0 <= i < len(question.choices) for i in picked):
            raise HTTPException(status_code=422, detail="An answer names a choice there is not.")
        if [question.choices[i].label for i in answer.picked] != answer.labels:
            raise HTTPException(status_code=409, detail=CHANGED)
        if not question.several and not picked:
            raise HTTPException(status_code=422, detail=f"'{question.ask}' needs an answer.")
        if not question.several and question.values_of is None and len(picked) > 1:
            raise HTTPException(status_code=422, detail=f"'{question.ask}' takes one answer.")
        self.asked.append({"question": question_json(question), "picked": picked})
        return picked


def question_json(question: Question) -> dict[str, Any]:
    return {
        "about": question.about,
        "ask": question.ask,
        "several": question.several,
        # Several values of one column may count: more than one, but at least one.
        "one_or_more": question.values_of is not None,
        "assumed": list(question.assumed),
        "choices": [
            {"label": c.label, "effect": c.effect, "group": c.group, "of": c.of, "chart": c.chart}
            for c in question.choices
        ],
        "limits": {"charts": MAX_CHARTS, "breakdowns": DIMENSIONS}
        if question.about == "menu"
        else None,
        "notes": list(question.notes),
    }


def survey_json(found: Survey) -> dict[str, Any]:
    return {
        "tables_seen": found.tables_seen,
        "tables_with_rows": found.tables_with_rows,
        "notes": list(found.notes),
        "candidates": [{"table": c.table, "reasons": list(c.reasons)} for c in found.candidates],
    }


def profile_json(profile: Profile) -> dict[str, Any]:
    """Every part of a profile with what it rests on: what the CLI shows on one screen."""
    certification = profile.certification
    return {
        "table": profile.fact.table,
        "pattern": profile.pattern,
        "dialect": profile.dialect,
        "status": profile.status,
        "digest": profile.digest,
        "plan": profile.plan_name,
        "joins": [
            {
                "table": j.table,
                "alias": j.alias,
                "on": ", ".join(f"{k} = {v}" for k, v in j.match.items()),
                "evidence": j.evidence.source,
            }
            for j in profile.joins
        ],
        "filters": [{"expr": f.expr, "evidence": f.evidence.source} for f in profile.filters],
        "roles": [
            {"name": n, "expr": r.expr, "unit": r.unit or "", "evidence": r.evidence.source}
            for n, r in profile.roles.items()
        ],
        "certified": None
        if certification is None
        else {
            "by": certification.by,
            "at": certification.at.isoformat(),
            "questions_asked": certification.questions_asked,
        },
    }


def checks_json(report: CheckReport | None) -> list[dict[str, Any]]:
    if report is None:
        return []
    return [
        {"name": r.name, "subject": r.subject, "outcome": r.outcome, "message": r.message}
        for r in report.results
    ]


def preview_json(shown: Preview) -> dict[str, Any]:
    return {
        "title": shown.title,
        "rows": [
            [
                {
                    "title": chart.title,
                    "type": chart.type,
                    "figures": [{"title": f.title, "currency": f.currency} for f in chart.figures],
                    "points": [
                        [None if of is None else _label(of), [_figure(v) for v in values]]
                        for of, values in chart.points
                    ],
                    "more": chart.more,
                    "read": chart.read,
                }
                for chart in row
            ]
            for row in shown.rows
        ],
    }


def _label(value: Any) -> str:
    """A breakdown's value as it is; the start of a period as its day."""
    return value.isoformat()[:10] if isinstance(value, date) else str(value)


def plan_json(plan: PublishPlan) -> dict[str, Any]:
    publication = plan.publication
    return {
        "title": publication.title,
        "slug": publication.slug,
        "charts": len(publication.queries),
        "dropped": {chart: list(lacking) for chart, lacking in publication.dropped.items()},
        "connection": plan.database.name,
        "account": plan.account,
        "published": not plan.creates,
        "url": plan.url,
        "differences": list(plan.differences),
        "changes": list(plan.changes),
        "removes": list(plan.removes),
        "grants": list(plan.grants),
    }


def kept_json(stored: StoredProfile) -> dict[str, Any]:
    return {"name": stored.name, **profile_json(stored.profile)}


def _figure(value: Any) -> Any:
    return float(value) if not isinstance(value, int | float | str | None) else value


@dataclass
class _Walked:
    replay: _Replay
    found: Survey | None
    done: Discovery | None
    question: Question | None


def create_dashboards_router(
    container: Container, auth_manager: AuthManager | None, app_env: str
) -> APIRouter:
    """Find, certify, publish and unpublish; every route needs ``admin`` and a
    caller without row rules or masked columns."""
    enabled = auth_manager is not None and auth_manager.enabled

    def unrestricted(http: Request) -> None:
        if scope_for(caller_of(http), container.settings.settings.masking, {}).is_restricted:
            raise HTTPException(
                status_code=403,
                detail="Dashboards are not available to a caller with row rules or masked columns",
            )

    deps = [Depends(auth_manager.require(Permission.ADMIN))] if enabled and auth_manager else []
    deps.append(Depends(unrestricted))
    router = APIRouter(prefix="/dashboards", tags=["Dashboards"], dependencies=deps)

    def dashboards() -> Dashboards:
        found = container.dashboards
        if found is None or found.profiler_for is None:
            raise HTTPException(status_code=501, detail="This build cannot make dashboards.")
        return found

    def profiler(service: Dashboards, gateway: DatabaseGateway, config: Any) -> TableProfiler:
        if service.profiler_for is None:  # dashboards() refused it already
            raise HTTPException(status_code=501, detail="This build cannot make dashboards.")
        return service.profiler_for(gateway, config)

    def may_change() -> None:
        # Unauthenticated, anyone who reaches the server could write to Superset.
        if not enabled and app_env != "development":
            raise HTTPException(
                status_code=409,
                detail="Authentication is off, so anyone could publish: turn it on first",
            )

    def actor(http: Request) -> str:
        caller = caller_of(http)
        return caller.name if caller is not None and caller.name else "console"

    def record(http: Request, action: AuditAction, database: str, table: str, change: str) -> None:
        caller = caller_of(http)
        container.audit.record(
            AuditEvent(
                action=action,
                database=database,
                table=table,
                actor=caller.name if caller else None,
                tenant=caller.tenant if caller else None,
                roles=tuple(caller.roles) if caller else (),
                request_id=request_id_of(http),
                change=change,
            )
        )

    def config_of(name: str) -> Any:
        try:
            return container.database(name)
        except DatabaseNotConfiguredError:
            raise HTTPException(status_code=404, detail=f"No database called '{name}'") from None

    @asynccontextmanager
    async def opened(name: str) -> AsyncIterator[tuple[Any, DatabaseGateway]]:
        config = config_of(name)
        try:
            async with container.open_gateway(config) as gateway:
                yield config, gateway
        except DriftError:
            raise
        except REFUSALS as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None

    def kept(name: str) -> StoredProfile:
        store = dashboards().store
        if store is None:
            raise HTTPException(status_code=501, detail="This configuration keeps no profiles.")
        try:
            return store.get(name)
        except ProfileStoreError:
            raise HTTPException(status_code=404, detail=f"No profile is kept as '{name}'") from None

    async def walk(
        body: DiscoverRequest,
        gateway: DatabaseGateway,
        config: Any,
        resumed: Resumed | None = None,
    ) -> _Walked:
        service = dashboards()
        try:
            dialect = service.dialect_of(config.type)
        except ProfileError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        language = container.settings.settings.i18n.default_language
        replay = _Replay(body.answers, resumed)
        seen: list[Survey] = []
        try:
            done = await discover(
                service,
                profiler(service, gateway, config),
                gateway,
                pattern=service.patterns["transactions"],
                dialect=dialect,
                languages=tuple(dict.fromkeys((language, "en"))),
                ask=replay,
                table=body.table,
                surveyed=seen.append,
                catalog=container.repository.load(body.database),
            )
        except _Needed as needed:
            return _Walked(replay, seen[0] if seen else None, None, needed.question)
        if resumed is None and len(replay.asked) != len(body.answers):
            raise HTTPException(status_code=409, detail=CHANGED)
        for said in body.answers:
            if said.about == "menu" and said.need:
                parts = [Unanswered(p.part, p.why, p.define) for p in said.unanswered]
                done = with_need(done, said.need, parts)
        return _Walked(replay, done.survey, done, None)

    def matcher() -> dict[str, Any] | None:
        settings = container.settings.settings
        if not settings.dashboards.match_text:
            return None
        slot = settings.llm.resolve("reasoning")
        return {
            "provider": slot.provider,
            "model": slot.model,
            "cloud": slot.is_cloud_provider,
        }

    async def recognised(gateway: DatabaseGateway, config: Any) -> list[dict[str, Any]]:
        """The kept profiles whose tables this database has: nothing needs asking for them."""
        service = dashboards()
        if service.store is None:
            return []
        found = await reusable_here(
            service.store,
            service.compiler,
            profiler(service, gateway, config),
            service.dialect_of(config.type),
            service.patterns["transactions"].ref,
        )
        return [{**kept_json(r.stored), "match": r.match} for r in found]

    @router.get("")
    async def overview() -> dict[str, Any]:
        """Whether Superset is configured, the databases a profile can be found in, and
        the certified profiles kept here."""
        service = dashboards()
        settings = container.settings
        store = service.store
        return {
            "superset": service.host_factory is not None,
            "superset_url": settings.superset.url if service.host_factory is not None else None,
            "may_change": enabled or app_env == "development",
            # The model a person's own words go to, or none: the menu is ticked by hand.
            "matching": matcher(),
            "databases": [
                {
                    "name": d.name,
                    "type": d.type,
                    "dialect": DIALECT_OF.get(d.type.lower()),
                    "connection": service.connection_for(d.name),
                }
                for d in settings.databases
            ],
            "profiles": [kept_json(s) for s in store.all()] if store is not None else [],
        }

    @router.get("/published")
    async def published() -> dict[str, list[dict[str, Any]]]:
        """Where each kept profile is published now: by its name, one entry a database."""
        service = dashboards()
        kept_here = service.store.all() if service.store is not None else []
        pairs = [
            (stored, d.name)
            for stored in kept_here
            for d in container.settings.databases
            if DIALECT_OF.get(d.type.lower()) == stored.profile.dialect
        ]
        try:
            async with service.open_publisher() as publisher:
                found = await publisher.published(
                    [(s.profile, service.connection_for(name)) for s, name in pairs]
                )
        except REFUSALS as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        there: dict[str, list[dict[str, Any]]] = {s.name: [] for s in kept_here}
        for (stored, name), held in zip(pairs, found, strict=True):
            if held is not None:
                there[stored.name].append({"database": name, "title": held.title, "url": held.url})
        return there

    @router.post("/discover")
    async def find(body: DiscoverRequest) -> dict[str, Any]:
        """Walk the database up to the next question, or to the end and the draft's checks."""
        changed = kept(body.change) if body.change else None
        resumed = Resumed(changed) if changed is not None else None
        async with opened(body.database) as (config, gateway):
            if changed is not None:
                dashboards().fits(changed.profile, config.type)
            walked = await walk(body, gateway, config, resumed)
            # Said once, before anything is answered: it reads the whole store.
            known = [] if body.answers or changed else await recognised(gateway, config)
            shown = None
            if walked.done is not None:
                shown = await preview(
                    dashboards(),
                    gateway,
                    walked.done.profile,
                    walked.done.report,
                    container.settings.settings.i18n.default_language,
                )
        answer: dict[str, Any] = {
            "database": body.database,
            "survey": survey_json(walked.found) if walked.found is not None else None,
            "asked": walked.replay.asked,
            "question": question_json(walked.question) if walked.question else None,
            "known": known,
            # What the dashboard being changed shows now, as the menu calls it.
            "shows": list(resumed.menu) if resumed is not None else None,
            "need": {"text": resumed.need, "unanswered": [asdict(u) for u in resumed.unanswered]}
            if resumed is not None and resumed.need
            else None,
        }
        done = walked.done
        if done is not None:
            stops = [r.name for r in done.report.stops]
            answer.update(
                table=done.chosen.table,
                profile=profile_json(done.profile),
                notes=list(done.notes),
                others=list(done.others[:8]),
                checks=checks_json(done.report),
                preview=preview_json(shown) if shown is not None else None,
                # What the checks counted, to be said in a sentence.
                rows=next(
                    (r.detail["rows"] for r in done.report.results if r.name == "has_rows"), 0
                ),
                dates=[
                    [r.detail["first"], r.detail["last"]]
                    for r in done.report.results
                    if r.name == "date_range" and r.detail["first"]
                ],
                stops=stops,
                can_certify=done.can_certify,
            )
        return answer

    @router.post("/match")
    async def match_text(body: MatchRequest) -> dict[str, Any]:
        """The menu's lines that say what ``text`` asks for, and what no line says. Ticks
        for the person to change: nothing is answered by this."""
        if matcher() is None:
            raise HTTPException(
                status_code=409,
                detail="Matching a text to the menu is off (settings.dashboards.match_text).",
            )
        async with opened(body.database) as (config, gateway):
            walked = await walk(body, gateway, config)
        menu = walked.question
        if menu is None or menu.about != "menu":
            raise HTTPException(status_code=409, detail=CHANGED)
        try:
            async with container.open_model() as model:
                found = await match(model, menu, body.text)
        except MatchError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        except Exception as error:  # no key, no such provider: its words may name either
            raise HTTPException(
                status_code=422,
                detail=f"The model could not be opened ({type(error).__name__}).",
            ) from None
        return {
            "choices": len(menu.choices),
            "picked": list(found.picked),
            "parts": [asdict(part) for part in found.parts],
        }

    @router.post("/certify", dependencies=[Depends(may_change)])
    async def certify(body: CertifyRequest, http: Request) -> dict[str, Any]:
        """Take the same answers again, certify what they make, and keep it here."""
        service = dashboards()
        replaces = kept(body.replaces) if body.replaces else None
        async with opened(body.database) as (config, gateway):
            walked = await walk(body, gateway, config)
            done = walked.done
            if done is None:
                raise HTTPException(status_code=409, detail="A question is still open.")
            if done.profile.digest != body.digest:
                raise HTTPException(status_code=409, detail=CHANGED)
            if done.report.stops:
                names = ", ".join(sorted({r.name for r in done.report.stops}))
                raise HTTPException(status_code=409, detail=f"Checks say stop: {names}.")
            profile = done.profile.called(body.name).certify(
                by=actor(http), at=datetime.now(UTC), questions_asked=done.interventions
            )
            stored = await service.keep(
                profile,
                profiler(service, gateway, config),
                datetime.now(UTC),
                done.answers,
                replaces,
            )
        if stored is None:
            raise HTTPException(status_code=501, detail="This configuration keeps no profiles.")
        record(
            http, "create", body.database, done.chosen.table, f"profile certified {profile.digest}"
        )
        return kept_json(stored)

    @asynccontextmanager
    async def publishing(body: ProfileRequest) -> AsyncIterator[dict[str, Any]]:
        service = dashboards()
        stored = kept(body.name)
        profile = stored.profile
        async with opened(body.database) as (config, gateway):
            service.fits(profile, config.type)
            lang = container.settings.settings.i18n.default_language
            asked = service.pattern_of(profile)
            profile, unborne = await borne_out(service.compiler, gateway, profile)
            pattern = service.pattern_of(profile)
            facts = await service.facts(gateway, profile)
            async with service.open_publisher() as publisher:
                yield {
                    "service": service,
                    "publisher": publisher,
                    "pattern": pattern,
                    "profile": profile,
                    "gateway": gateway,
                    "config": config,
                    "left_out": [
                        asked.charts[c].title_for(lang, profile.names(lang)) or c for c in unborne
                    ],
                    "options": {
                        "connection": service.connection_for(body.database),
                        "schema": facts,
                        "lang": lang,
                    },
                }

    @router.post("/status")
    async def status(body: PublishRequest) -> dict[str, Any]:
        """What Superset holds for a kept profile, and what publishing it with ``title``
        would change. Changes nothing."""
        async with publishing(body) as work:
            plan = await work["publisher"].plan(
                work["pattern"],
                work["profile"],
                source=work["gateway"],
                check=False,
                allow_draft=True,
                title=body.title or None,
                **work["options"],
            )
        return {**plan_json(plan), "left_out": work["left_out"]}

    @router.post("/publish", dependencies=[Depends(may_change)])
    async def publish(body: PublishRequest, http: Request) -> dict[str, Any]:
        """Check the profile on the database, publish it, and compare Superset's totals."""
        try:
            async with publishing(body) as work:
                if await work["service"].changed_since_certified(
                    work["profile"], work["gateway"], work["config"]
                ):
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "A table this profile reads has changed since it was certified "
                            "(a column it reads is gone or is of another kind). Find the "
                            "dashboard again."
                        ),
                    )
                report = await work["publisher"].publish(
                    work["pattern"],
                    work["profile"],
                    source=work["gateway"],
                    title=body.title or None,
                    force=body.force,
                    **work["options"],
                )
        except DriftError as error:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "The dashboard was changed in Superset since it was published.",
                    "differences": list(error.differences),
                },
            ) from None
        record(
            http,
            "create" if report.created else "update",
            body.database,
            work["profile"].fact.table,
            f"dashboard publish {report.url}",
        )
        return {
            "url": report.url,
            "created": report.created,
            "charts": report.charts,
            "figures": {name: _figure(value) for name, value in report.figures.items()},
            "compared": report.compared,
            "removed": list(report.removed),
            "dropped": {c: list(lacking) for c, lacking in report.dropped.items()},
            "left_out": work["left_out"],
            "warnings": list(report.warnings),
        }

    @router.post("/unpublish", dependencies=[Depends(may_change)])
    async def unpublish(body: ProfileRequest, http: Request) -> dict[str, Any]:
        """Remove the dashboard, its charts and its dataset from Superset."""
        async with publishing(body) as work:
            removed = await work["publisher"].unpublish(
                work["pattern"], work["profile"], connection=work["options"]["connection"]
            )
        if removed:
            record(http, "delete", body.database, work["profile"].fact.table, "dashboard unpublish")
        return {"removed": removed}

    @router.delete("/profiles/{name}", dependencies=[Depends(may_change)])
    async def forget(name: str, http: Request) -> dict[str, Any]:
        """Stop keeping a profile. A dashboard already published is not touched."""
        stored = kept(name)
        store = dashboards().store
        assert store is not None  # noqa: S101 - kept() refused otherwise
        store.remove(name)
        record(http, "delete", "", stored.profile.fact.table, f"profile forget {name}")
        return {"forgotten": name}

    return router
