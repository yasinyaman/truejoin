"""Profiles and dashboards from the command line.

    truejoin profile check     -d <database> -f profile.yaml
    truejoin profile certify   -d <database> -f profile.yaml
    truejoin dashboard auto      -d <database>            (find the tables and draft a profile)
    truejoin dashboard status    -d <database> -f profile.yaml
    truejoin dashboard publish   -d <database> -f profile.yaml [--dry-run]
    truejoin dashboard unpublish -d <database> -f profile.yaml

``-d`` names a database of the configuration: the checks are asked of it.
The dashboard is published through the Superset connection of the same name
(``superset.connections`` or ``--connection`` says otherwise).
"""

from __future__ import annotations

import asyncio
import getpass
import sys
from collections.abc import AsyncIterator, Callable, Coroutine, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click

from truejoin.application.container import Container
from truejoin.application.dashboards.asking import with_effects
from truejoin.application.dashboards.discovery import survey
from truejoin.application.dashboards.drafting import (
    DIMENSIONS,
    DraftError,
    draft,
    offered_breakdowns,
    with_breakdowns,
)
from truejoin.application.dashboards.linking import (
    open_columns,
    open_links,
    with_document,
    with_links,
)
from truejoin.application.dashboards.publishing import DriftError, PublishError, PublishPlan
from truejoin.application.dashboards.reuse import Reusable, fingerprint_here, reusable_here
from truejoin.application.dashboards.service import Dashboards, DashboardsNotConfiguredError
from truejoin.domain.dashboards.checks import CheckReport
from truejoin.domain.dashboards.pattern import Pattern, PatternError
from truejoin.domain.dashboards.profile import Profile, ProfileError
from truejoin.domain.dashboards.questions import (
    Choice,
    Question,
    afterwards,
    answered,
    follows,
)
from truejoin.domain.gateway.errors import DatabaseNotConfiguredError
from truejoin.domain.governance.audit import AuditAction, AuditEvent
from truejoin.ports.dashboard_host import DashboardHostError
from truejoin.ports.database import DatabaseGateway
from truejoin.ports.dataset_sql import DatasetSqlError, TableFacts
from truejoin.ports.profile_store import ProfileStore, ProfileStoreError
from truejoin.ports.table_profiler import TableProfileError

_MARKS = {"pass": "ok  ", "info": "info", "warn": "WARN", "stop": "STOP"}

_config = click.option(
    "-c",
    "--config",
    "config_path",
    envvar="CONFIG_PATH",
    default="config/database.yaml",
    show_default=True,
    type=click.Path(),
    help="Config file (YAML); also read from CONFIG_PATH",
)


def _group(function: Callable[..., None]) -> Callable[..., None]:
    return _config(click.pass_context(function))


_database = click.option("-d", "--database", required=True, help="Database config name")
_file = click.option(
    "-f",
    "--file",
    "path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="The profile (YAML)",
)
_connection = click.option(
    "--connection", default=None, help="Superset connection (default: the database's name)"
)
_copy = click.option("--copy", default="", help="A second dashboard beside the first, by this name")
_accept = click.option(
    "--accept", multiple=True, metavar="CHECK", help="Accept a check that says stop, by name"
)


@dataclass
class _Work:
    """A profile, the database it reads and what was learnt about both."""

    container: Container
    dashboards: Dashboards
    database: str
    config: Any
    path: Path
    profile: Profile
    pattern: Pattern
    gateway: DatabaseGateway
    facts: dict[str, TableFacts]

    def record(self, action: AuditAction, change: str) -> None:
        """Audit a change made here: names only, never the profile's text."""
        try:
            actor = f"cli:{getpass.getuser()}"
        except Exception:  # no login name in this environment
            actor = "cli"
        self.container.audit.record(
            AuditEvent(
                action=action,
                database=self.database,
                table=self.profile.fact.table,
                actor=actor,
                change=change,
            )
        )


@asynccontextmanager
async def _work(ctx: click.Context, database: str, path: Path) -> AsyncIterator[_Work]:
    factory = ctx.obj.get("container_factory")
    if factory is None:
        raise click.UsageError("No container factory configured; run through `truejoin`.")
    container: Container = factory(ctx.obj["config_path"])
    dashboards = container.dashboards
    if dashboards is None:
        raise click.ClickException("This build has no dashboards.")
    try:
        config = container.database(database)
    except DatabaseNotConfiguredError:
        raise click.ClickException(f"Database config '{database}' not found") from None
    profile = dashboards.read_profile(path.read_text(encoding="utf-8"), str(path))
    pattern = dashboards.pattern_of(profile)
    dashboards.fits(profile, config.type)
    async with container.open_gateway(config) as gateway:
        facts = await dashboards.facts(gateway, profile)
        yield _Work(container, dashboards, database, config, path, profile, pattern, gateway, facts)


def _run(work: Coroutine[Any, Any, None]) -> None:
    """Run a command; what it may fail with is said in one line, not a traceback."""
    try:
        asyncio.run(work)
    except DriftError as error:
        click.echo("Not published: the dashboard was changed in Superset.", err=True)
        for difference in error.differences:
            click.echo(f"  - {difference}", err=True)
        click.echo("Use --force to write over it, or --copy NAME to publish beside it.", err=True)
        sys.exit(1)
    except (
        PublishError,
        DashboardHostError,
        DashboardsNotConfiguredError,
        DatasetSqlError,
        DraftError,
        PatternError,
        ProfileStoreError,
        ProfileError,
        TableProfileError,
        ValueError,
    ) as error:
        click.echo(f"Error: {error}", err=True)
        sys.exit(1)


def _figure(value: Any) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".") if isinstance(value, float) else str(value)


def _show_checks(report: CheckReport, accepted: frozenset[str] = frozenset()) -> None:
    for result in report.results:
        mark = _MARKS[result.outcome]
        if result.outcome == "stop" and result.name in accepted:
            mark = "acpt"
        about = f" [{result.subject}]" if result.subject else ""
        click.echo(f"  {mark}  {result.name}{about}: {result.message}")


# -- profile ------------------------------------------------------------------


@click.group()
@_group
def profile(ctx: click.Context, config_path: str) -> None:
    """Check and certify a profile: how a database's tables make a dashboard."""
    ctx.obj = {**(ctx.obj or {}), "config_path": config_path}


@profile.command()
@_database
@_file
@click.pass_context
def check(ctx: click.Context, database: str, path: Path) -> None:
    """Ask the database whether the profile reads it right. Changes nothing."""
    _run(_check(ctx, database, path))


async def _check(ctx: click.Context, database: str, path: Path) -> None:
    async with _work(ctx, database, path) as work:
        report = await work.dashboards.checker().check(work.profile, work.gateway, work.facts)
        drawn = work.profile.drawn(work.pattern)
        click.echo(f"{path}: {work.profile.status}, {work.profile.pattern} on {database}")
        _show_checks(report)
        for chart, lacking in drawn.dropped.items():
            click.echo(f"  info  not drawn: {chart} (no {', '.join(lacking)})")
        if report.stops:
            click.echo(f"{len(report.stops)} check(s) say stop.", err=True)
            sys.exit(1)
        click.echo(f"Nothing stops it ({len(report.warnings)} warning(s)).")


@profile.command()
@_database
@_file
@_accept
@click.option("--by", default=None, help="Who certifies (default: the login name)")
@click.option(
    "-o",
    "--output",
    default=None,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Write the certified profile here (default: over the file)",
)
@click.pass_context
def certify(
    ctx: click.Context,
    database: str,
    path: Path,
    accept: tuple[str, ...],
    by: str | None,
    output: Path | None,
) -> None:
    """Certify the profile as it reads now, once its checks pass.

    A certification is of what the profile reads: change a condition or an
    expression afterwards and it is a draft again.
    """
    _run(_certify(ctx, database, path, frozenset(accept), by, output))


async def _certify(
    ctx: click.Context,
    database: str,
    path: Path,
    accept: frozenset[str],
    by: str | None,
    output: Path | None,
) -> None:
    async with _work(ctx, database, path) as work:
        report = await work.dashboards.checker().check(work.profile, work.gateway, work.facts)
        _show_checks(report, accept)
        blocking = report.blocking(accept)
        if blocking:
            names = ", ".join(sorted({r.name for r in blocking}))
            click.echo(
                f"Not certified: {names}. Fix the profile, or accept by name: --accept {names}",
                err=True,
            )
            sys.exit(1)
        who = by or getpass.getuser()
        accepted = tuple(sorted({r.name for r in report.stops}))
        certified = work.profile.certify(by=who, at=datetime.now(UTC), accepted=accepted)
        target = output or path
        target.write_text(work.dashboards.write_profile(certified), encoding="utf-8")
        work.record("update", f"profile certify {certified.digest}")
        click.echo(f"Certified by {who}: {target} ({certified.digest})")
        await _keep(work.dashboards, certified, work.gateway, work.config)


async def _keep(
    dashboards: Dashboards, profile: Profile, gateway: DatabaseGateway, config: Any
) -> None:
    """Keep a profile just certified, so the same database is recognised next time."""
    if dashboards.profiler_for is None:
        return
    try:
        kept = await dashboards.keep(
            profile, dashboards.profiler_for(gateway, config), datetime.now(UTC)
        )
    except (ProfileStoreError, TableProfileError) as error:
        click.echo(f"  note: not kept for next time: {error}", err=True)
        return
    if kept is not None:
        click.echo(f"Kept as {kept.name}: a database with the same tables will not be asked again.")


@profile.command(name="list")
@click.pass_context
def list_profiles(ctx: click.Context) -> None:
    """List the certified profiles kept on this installation."""
    store = _store(ctx)
    kept = store.all()
    if not kept:
        click.echo("No profile is kept yet.")
    for stored in kept:
        certification = stored.profile.certification
        assert certification is not None  # the store keeps certified profiles only
        click.echo(
            f"{stored.name}  {stored.profile.fact.table} ({stored.profile.dialect}), "
            f"certified by {certification.by} on {certification.at:%Y-%m-%d} "
            f"after {certification.questions_asked} question(s)"
        )


@profile.command()
@click.argument("name")
@click.pass_context
def show(ctx: click.Context, name: str) -> None:
    """Print a kept profile as the file it can be used as."""
    try:
        stored = _store(ctx).get(name)
    except ProfileStoreError as error:
        raise click.ClickException(str(error)) from None
    factory = ctx.obj["container_factory"]
    click.echo(factory(ctx.obj["config_path"]).dashboards.write_profile(stored.profile), nl=False)


@profile.command()
@click.argument("name")
@click.pass_context
def forget(ctx: click.Context, name: str) -> None:
    """Stop keeping a profile. Dashboards already published are not touched."""
    try:
        removed = _store(ctx).remove(name)
    except ProfileStoreError as error:
        raise click.ClickException(str(error)) from None
    click.echo("Forgotten." if removed else "No such profile is kept.")


def _store(ctx: click.Context) -> ProfileStore:
    factory = ctx.obj.get("container_factory")
    if factory is None:
        raise click.UsageError("No container factory configured; run through `truejoin`.")
    dashboards = factory(ctx.obj["config_path"]).dashboards
    if dashboards is None or dashboards.store is None:
        raise click.ClickException("This configuration keeps no profiles.")
    return dashboards.store


# -- dashboard ----------------------------------------------------------------


@click.group()
@_group
def dashboard(ctx: click.Context, config_path: str) -> None:
    """Publish a certified profile to Superset as a dashboard.

    What Superset shows is read by Superset's own database account: the row
    rules, masks and audit of this server do not apply to it.
    """
    ctx.obj = {**(ctx.obj or {}), "config_path": config_path}


def _show_plan(plan: PublishPlan) -> None:
    publication = plan.publication
    click.echo(f"Dashboard: {publication.title} ({publication.slug})")
    click.echo(
        f"Connection: {plan.database.name} ({plan.database.backend}), read as {plan.account}"
    )
    click.echo(f"Charts: {len(publication.queries)}")
    for chart, lacking in publication.dropped.items():
        click.echo(f"  not drawn: {chart} (no {', '.join(lacking)})")
    if plan.creates:
        click.echo("In Superset: not published yet")
    elif plan.differences:
        click.echo("In Superset: published, and changed there since:")
        for difference in plan.differences:
            click.echo(f"  - {difference}")
    else:
        click.echo("In Superset: published, as it was left")
    if plan.changes and not plan.creates:
        click.echo(f"Publishing now would rewrite: {', '.join(plan.changes)}")
    for title in plan.removes:
        click.echo(f"  would remove: {title}")


def _options(work: _Work, connection: str | None) -> dict[str, Any]:
    return {
        "connection": connection or work.dashboards.connection_for(work.database),
        "schema": work.facts,
    }


@dashboard.command()
@_database
@click.option("--table", default=None, help="The fact table (default: asked, from the candidates)")
@click.option(
    "-o",
    "--output",
    default=None,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Where to write the profile (default: <database>-<table>.yaml)",
)
@click.option("--lang", default=None, help="Language for names kept per language")
@click.option("--by", default=None, help="Who certifies (default: the login name)")
@click.option(
    "--no-input",
    is_flag=True,
    help="Ask nothing: take the first candidate, leave every question open, write a draft",
)
@click.option(
    "--yes",
    is_flag=True,
    help="Certify without asking, only for a kept profile whose tables are the same here",
)
@click.option("--fresh", is_flag=True, help="Ignore the kept profiles and look at the database")
@click.pass_context
def auto(  # noqa: PLR0913
    ctx: click.Context,
    database: str,
    table: str | None,
    output: Path | None,
    lang: str | None,
    by: str | None,
    no_input: bool,
    yes: bool,
    fresh: bool,
) -> None:
    """Find what a dashboard could be made from, and draft its profile.

    Reads the database's catalog and asks it for counts and sums; no rows
    are copied. What it cannot tell from the data it asks, with the choices
    and what each comes to. Nothing is published: the result is a profile
    file, certified only if you say so here.
    """
    _run(_auto(ctx, database, table, output, lang, by, no_input, yes, fresh))


async def _auto(  # noqa: PLR0912, PLR0915 - one screen, top to bottom
    ctx: click.Context,
    database: str,
    table: str | None,
    output: Path | None,
    lang: str | None,
    by: str | None,
    no_input: bool,
    yes: bool = False,
    fresh: bool = False,
) -> None:
    factory = ctx.obj.get("container_factory")
    if factory is None:
        raise click.UsageError("No container factory configured; run through `truejoin`.")
    container: Container = factory(ctx.obj["config_path"])
    dashboards = container.dashboards
    if dashboards is None or dashboards.profiler_for is None:
        raise click.ClickException("This build cannot discover profiles.")
    try:
        config = container.database(database)
    except DatabaseNotConfiguredError:
        raise click.ClickException(f"Database config '{database}' not found") from None
    dialect = dashboards.dialect_of(config.type)
    pattern = dashboards.patterns["transactions"]
    language = lang or container.settings.settings.i18n.default_language
    languages = tuple(dict.fromkeys((language, "en")))

    async with container.open_gateway(config) as gateway:
        profiler = dashboards.profiler_for(gateway, config)
        if dashboards.store is not None and not fresh:
            known = await reusable_here(
                dashboards.store, dashboards.compiler, profiler, dialect, pattern.ref
            )
            for reusable in known:
                if table is not None and reusable.stored.profile.fact.table != table:
                    continue
                if await _reuse(
                    container, dashboards, database, config, gateway, reusable, output, by, yes,
                    no_input,
                ):  # fmt: skip
                    return
        if yes:
            click.echo("--yes applies to a kept profile whose tables are the same here; none is.")
        found = await survey(profiler)
        click.echo(
            f"{database}: {found.tables_seen} tables, {found.tables_with_rows} with rows. "
            f"What a dashboard could be made from:"
        )
        for note in found.notes:
            click.echo(f"  note: {note}")
        if not found.candidates:
            raise click.ClickException(
                "No table with an amount and a date was found: nothing to draft from."
            )
        for number, candidate in enumerate(found.candidates, start=1):
            click.echo(f"  {number}. {candidate.table}: {'; '.join(candidate.reasons)}")

        interventions = 0
        if table is not None:
            chosen = next((c for c in found.candidates if c.table == table), None)
            if chosen is None:
                raise click.ClickException(f"'{table}' is not among the candidates above")
        elif no_input or len(found.candidates) == 1:
            chosen = found.candidates[0]
        else:
            number = click.prompt(
                "Which one", type=click.IntRange(1, len(found.candidates)), default=1
            )
            chosen = found.candidates[number - 1]
            interventions += 1

        left_open: list[str] = []

        def put(question: Question) -> list[int] | None:
            """Show a question; the answer, or None where nothing is asked."""
            click.echo(f"\n{question.ask}")
            for number, choice in enumerate(question.choices, start=1):
                effect = f"  ({choice.effect})" if choice.effect else ""
                ticked = "*" if question.several and number - 1 in question.assumed else " "
                click.echo(f" {ticked}{number}. {choice.label}{effect}")
            if no_input:
                left_open.append(question.about)
                return None
            return _ask(question)

        # Where the database does not say what hangs on what, that is asked first:
        # the draft is made from the answers, not from a guess.
        for question in await open_links(profiler, found, chosen):
            picked = put(question)
            if picked is None:
                picked = list(question.assumed)
            else:
                interventions += 1
            chosen = with_document(found, chosen, question, picked)
        for question in await open_columns(profiler, found, chosen):
            picked = put(question)
            if picked is None:
                picked = list(question.assumed)
            else:
                interventions += 1
            found = with_links(found, question, picked)

        made = await draft(
            profiler, found, chosen, pattern=pattern, dialect=dialect, languages=languages,
            compiler=dashboards.compiler, source=gateway,
        )  # fmt: skip
        profile = made.profile
        waiting = list(made.questions)
        last: Question | None = None
        while waiting:
            question = await with_effects(dashboards.compiler, gateway, profile, waiting.pop(0))
            picked = put(question)
            if picked is None:
                continue
            interventions += 1
            profile = answered(profile, question, picked)
            waiting[:0] = follows(question, picked)
            last = afterwards(question, picked, last)
            if not waiting and last is not None:
                waiting, last = [last], None

        # Which breakdowns the dashboard shows is a choice the data does not settle:
        # the four the draft ranked first are ticked, the person may swap any.
        offered = offered_breakdowns(made.breakdowns)
        if offered and not no_input:
            current = [r.expr for n, r in profile.roles.items() if n.startswith("dimension_")]
            breakdowns = Question(
                about="breakdowns",
                ask=f"What should the amounts be broken down by (at most {DIMENSIONS})?",
                choices=tuple(
                    Choice(label=f"{b.title}: {b.expr}", effect=f"{b.values} values")
                    for b in offered
                ),
                assumed=tuple(i for i, b in enumerate(offered) if b.expr in current),
                several=True,
            )
            picked = put(breakdowns) or []
            while len(picked) > DIMENSIONS:
                click.echo(f"  At most {DIMENSIONS}.")
                picked = _ask(breakdowns)
            if sorted(offered[i].expr for i in picked) != sorted(current):
                profile = with_breakdowns(profile, [offered[i] for i in picked])
                interventions += 1

        _show_profile(
            profile,
            made.notes,
            [
                b.expr
                for b in made.breakdowns
                if b.expr not in [r.expr for r in profile.roles.values()]
            ],
        )

        facts = await dashboards.facts(gateway, profile)
        report = await dashboards.checker().check(profile, gateway, facts)
        click.echo("\nChecks:")
        _show_checks(report)

        target = output or Path(f"{database}-{_file_name(chosen.table)}.yaml")
        certified = False
        if left_open:
            click.echo(f"\nLeft open: {', '.join(left_open)}. Written as a draft.")
        elif report.stops:
            click.echo(f"\n{len(report.stops)} check(s) say stop. Written as a draft.")
        elif not no_input and click.confirm("\nCertify this profile as it reads?", default=False):
            who = by or getpass.getuser()
            profile = profile.certify(by=who, at=datetime.now(UTC), questions_asked=interventions)
            certified = True
            interventions += 1
        target.write_text(dashboards.write_profile(profile), encoding="utf-8")
        container.audit.record(
            AuditEvent(
                action="create",
                database=database,
                table=chosen.table,
                actor=f"cli:{by or getpass.getuser()}",
                change=f"profile {'certified' if certified else 'drafted'} {profile.digest}",
            )
        )
        click.echo(
            f"{'Certified' if certified else 'Draft'}: {target} ({profile.digest}), "
            f"after {interventions} answer(s) from you."
        )
        if certified:
            await _keep(dashboards, profile, gateway, config)
        click.echo(
            f"Next: truejoin dashboard publish -d {database} -f {target}"
            + ("" if certified else " --draft")
        )


def _show_profile(profile: Profile, notes: Sequence[str] = (), others: Sequence[str] = ()) -> None:
    """The profile on one screen: every part with what it rests on."""
    click.echo(f"\nProfile for {profile.fact.table} ({profile.pattern}):")
    for join in profile.joins:
        click.echo(
            f"  join    {join.table} as {join.alias} on {join.match}  [{join.evidence.source}]"
        )
    for row_filter in profile.filters:
        click.echo(f"  rows    {row_filter.expr}  [{row_filter.evidence.source}]")
    for name, role in profile.roles.items():
        unit = f" in {role.unit}" if role.unit else ""
        click.echo(f"  {name:<12}{role.expr}{unit}  [{role.evidence.source}]")
    for note in notes:
        click.echo(f"  note: {note}")
    if others:
        click.echo(f"  other breakdowns found: {', '.join(list(others)[:8])}")


async def _reuse(  # noqa: PLR0913
    container: Container,
    dashboards: Dashboards,
    database: str,
    config: Any,
    gateway: DatabaseGateway,
    found: Reusable,
    output: Path | None,
    by: str | None,
    yes: bool,
    no_input: bool,
) -> bool:
    """Offer a profile certified on a database like this one. False when it does not hold here."""
    stored = found.stored
    was = stored.profile.certification
    assert was is not None  # the store keeps certified profiles only
    same = (
        "the tables it reads are the same here"
        if found.match == "exact"
        else "every column it reads is here; these tables have other columns that differ"
    )
    click.echo(
        f"A profile for {stored.profile.fact.table} is on file ({stored.name}), certified by "
        f"{was.by} on {was.at:%Y-%m-%d} after {was.questions_asked} question(s): {same}."
    )
    # What was approved there is a draft here until its checks pass on this data.
    profile = stored.profile.as_draft()
    _show_profile(profile)
    facts = await dashboards.facts(gateway, profile)
    report = await dashboards.checker().check(profile, gateway, facts)
    click.echo("\nChecks:")
    accepted = frozenset(was.accepted)
    _show_checks(report, accepted)
    if report.blocking(accepted):
        click.echo(
            "\nIt does not hold on this database (an installation that was changed, or other "
            "data). Looking at the database afresh.\n"
        )
        return False

    target = output or Path(f"{database}-{_file_name(profile.fact.table)}.yaml")
    answers = 0
    # Saying yes beforehand is allowed for the same tables only, and is still someone's yes.
    agreed = yes and found.match == "exact"
    if not agreed and not no_input:
        agreed = click.confirm("\nCertify it for this database?", default=False)
        answers = 1
    if agreed:
        who = by or getpass.getuser()
        profile = profile.certify(by=who, at=datetime.now(UTC), accepted=was.accepted)
    target.write_text(dashboards.write_profile(profile), encoding="utf-8")
    container.audit.record(
        AuditEvent(
            action="create",
            database=database,
            table=profile.fact.table,
            actor=f"cli:{by or getpass.getuser()}",
            change=f"profile {'certified' if agreed else 'drafted'} {profile.digest} from {stored.name}",
        )
    )
    click.echo(
        f"{'Certified' if agreed else 'Draft'}: {target} ({profile.digest}), no questions asked, "
        f"{answers} answer(s) from you."
    )
    if not agreed:
        click.echo("To look at the database afresh instead: truejoin dashboard auto --fresh")
    click.echo(
        f"Next: truejoin dashboard publish -d {database} -f {target}"
        + ("" if agreed else " --draft")
    )
    return True


def _file_name(table: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in table.lower()).strip("-") or "table"


def _ask(question: Question) -> list[int]:
    """One answer, or for a question about values several: "1,3"."""
    count = len(question.choices)
    if question.several:
        ticked = ",".join(str(index + 1) for index in question.assumed) or "0"
        while True:
            said = click.prompt("Answer (numbers, comma-separated; 0 for none)", default=ticked)
            try:
                picked = sorted(
                    {int(part) - 1 for part in said.replace(" ", "").split(",") if part}
                )
            except ValueError:
                picked = [count]
            if picked == [-1]:
                return []
            if all(0 <= index < count for index in picked):
                return picked
            click.echo(f"  Give numbers between 1 and {count}, or 0.")
    if question.values_of is None:
        number = click.prompt(
            "Answer", type=click.IntRange(1, count), default=question.assumed[0] + 1
        )
        return [number - 1]
    while True:
        said = click.prompt("Answer (one or more, comma-separated)", default="1")
        try:
            picked = sorted({int(part) - 1 for part in said.replace(" ", "").split(",") if part})
        except ValueError:
            picked = []
        if picked and all(0 <= index < count for index in picked):
            return picked
        click.echo(f"  Give numbers between 1 and {count}.")


@dashboard.command()
@_database
@_file
@_connection
@_copy
@click.pass_context
def status(
    ctx: click.Context, database: str, path: Path, connection: str | None, copy: str
) -> None:
    """Say what Superset holds for this profile. Changes nothing."""
    _run(_status(ctx, database, path, connection, copy))


async def _status(
    ctx: click.Context, database: str, path: Path, connection: str | None, copy: str
) -> None:
    async with _work(ctx, database, path) as work, work.dashboards.open_publisher() as publisher:
        plan = await publisher.plan(
            work.pattern,
            work.profile,
            copy=copy,
            allow_draft=True,
            lang=work.container.settings.settings.i18n.default_language,
            **_options(work, connection),
        )
        click.echo(f"Profile: {work.profile.status}")
        _show_plan(plan)


@dashboard.command()
@_database
@_file
@_connection
@_copy
@_accept
@click.option("--dry-run", is_flag=True, help="Check everything and say what would happen")
@click.option("--force", is_flag=True, help="Write over changes made in Superset")
@click.option("--draft", is_flag=True, help="Publish a profile nobody certified")
@click.option("--lang", default=None, help="Language of titles (default: i18n.default_language)")
@click.option("--title", default=None, help="The dashboard's title")
@click.pass_context
def publish(  # noqa: PLR0913
    ctx: click.Context,
    database: str,
    path: Path,
    connection: str | None,
    copy: str,
    accept: tuple[str, ...],
    dry_run: bool,
    force: bool,
    draft: bool,
    lang: str | None,
    title: str | None,
) -> None:
    """Check the profile, publish it, and compare what Superset shows with the source."""
    _run(
        _publish(ctx, database, path, connection, copy, accept, dry_run, force, draft, lang, title)
    )


async def _publish(  # noqa: PLR0913
    ctx: click.Context,
    database: str,
    path: Path,
    connection: str | None,
    copy: str,
    accept: tuple[str, ...],
    dry_run: bool,
    force: bool,
    draft: bool,
    lang: str | None,
    title: str | None,
) -> None:
    async with _work(ctx, database, path) as work, work.dashboards.open_publisher() as publisher:
        if work.profile.status == "certified" and not work.dashboards.certified_here(work.profile):
            if not draft:
                raise PublishError(
                    "The profile was certified somewhere else, not on this installation. "
                    f"Certify it here (truejoin profile certify -d {database} -f {path}), "
                    "or publish it as a draft on purpose (--draft)."
                )
            work.profile = work.profile.as_draft()
        await _unchanged_since_certified(work)
        options = {
            **_options(work, connection),
            "source": work.gateway,
            "lang": lang or work.container.settings.settings.i18n.default_language,
            "title": title,
            "copy": copy,
            "allow_draft": draft,
            "accept": frozenset(accept),
        }
        if dry_run:
            plan = await publisher.plan(work.pattern, work.profile, **options)
            if plan.checks:
                _show_checks(plan.checks, frozenset(accept))
            _show_plan(plan)
            click.echo("Needs, for the Superset account:")
            for statement in plan.grants:
                click.echo(f"  {statement}")
            if plan.differences and not force:
                click.echo("Would stop: the dashboard was changed in Superset.", err=True)
                sys.exit(1)
            click.echo("Dry run: nothing was written.")
            return

        report = await publisher.publish(work.pattern, work.profile, force=force, **options)
        work.record("create" if report.created else "update", f"dashboard publish {report.url}")
        click.echo(f"{'Published' if report.created else 'Updated'}: {report.url}")
        click.echo(f"Charts: {report.charts}; totals as at the source: " + ", ".join(
            f"{name}={_figure(value)}" for name, value in report.figures.items()
        ))  # fmt: skip
        for removed in report.removed:
            click.echo(f"  removed: {removed}")
        for chart, lacking in report.dropped.items():
            click.echo(f"  not drawn: {chart} (no {', '.join(lacking)})")
        for warning in report.warnings:
            click.echo(f"  warning: {warning}")


async def _unchanged_since_certified(work: _Work) -> None:
    """Stop when a column the profile reads is not what it was when the profile was certified.

    A column that changed its kind (a date that became text) can still run and
    mean something else. The fingerprint kept with the certification says what
    the tables were; what they are is read from the catalog now.
    """
    dashboards = work.dashboards
    if dashboards.store is None or dashboards.profiler_for is None:
        return
    if work.profile.status != "certified":
        return
    kept = next(
        (k for k in dashboards.store.all() if k.profile.definition == work.profile.definition), None
    )
    if kept is None:
        return
    here = await fingerprint_here(
        dashboards.compiler, dashboards.profiler_for(work.gateway, work.config), work.profile
    )
    if kept.fingerprint.against(here) == "none":
        raise PublishError(
            "A table this profile reads has changed since it was certified (a column it "
            "reads is gone or is of another kind). Look at the database again "
            f"(truejoin dashboard auto -d {work.database} --fresh) or certify the profile "
            "again if the change is meant."
        )


@dashboard.command()
@_database
@_file
@_connection
@_copy
@click.option("--yes", is_flag=True, help="Do not ask")
@click.pass_context
def unpublish(
    ctx: click.Context, database: str, path: Path, connection: str | None, copy: str, yes: bool
) -> None:
    """Remove the dashboard, its charts and its dataset from Superset."""
    if not yes:
        click.confirm("Remove the dashboard from Superset?", abort=True)
    _run(_unpublish(ctx, database, path, connection, copy))


async def _unpublish(
    ctx: click.Context, database: str, path: Path, connection: str | None, copy: str
) -> None:
    async with _work(ctx, database, path) as work, work.dashboards.open_publisher() as publisher:
        name = connection or work.dashboards.connection_for(work.database)
        if await publisher.unpublish(work.pattern, work.profile, connection=name, copy=copy):
            work.record("delete", "dashboard unpublish")
            click.echo("Removed.")
        else:
            click.echo("Nothing to remove: it is not published.")
