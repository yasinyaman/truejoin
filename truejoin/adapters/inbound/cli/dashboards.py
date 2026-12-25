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
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click

from truejoin.application.container import Container
from truejoin.application.dashboards.auto import DiscoveryError, Resumed, discover, with_need
from truejoin.application.dashboards.discovery import Survey
from truejoin.application.dashboards.drafting import DraftError
from truejoin.application.dashboards.matching import MAX_TEXT, Matched, MatchError, match
from truejoin.application.dashboards.menu import borne_out
from truejoin.application.dashboards.publishing import DriftError, PublishError, PublishPlan
from truejoin.application.dashboards.reuse import Reusable, reusable_here
from truejoin.application.dashboards.service import Dashboards, DashboardsNotConfiguredError
from truejoin.domain.dashboards.checks import CheckReport
from truejoin.domain.dashboards.pattern import Pattern, PatternError
from truejoin.domain.dashboards.plan import Plan
from truejoin.domain.dashboards.profile import Profile, ProfileError
from truejoin.domain.dashboards.questions import Answered, Question
from truejoin.domain.gateway.errors import DatabaseNotConfiguredError
from truejoin.domain.governance.audit import AuditAction, AuditEvent
from truejoin.ports.dashboard_host import DashboardHostError
from truejoin.ports.database import DatabaseGateway
from truejoin.ports.dataset_sql import DatasetSqlError, TableFacts
from truejoin.ports.profile_store import ProfileStore, ProfileStoreError, StoredProfile
from truejoin.ports.table_profiler import TableProfileError

#: Why a part of what was asked for is not on the dashboard, said to a person.
WHY_SAID = {
    "not_in_database": "the database does not hold it",
    "excluded_rows": "it counts rows this dashboard leaves out",
    "other_table": "it is in a table this dashboard does not read",
    "calculation": "no line of the menu works it out",
}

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
    dashboards: Dashboards,
    profile: Profile,
    gateway: DatabaseGateway,
    config: Any,
    answers: Sequence[Answered] = (),
    replaces: StoredProfile | None = None,
) -> None:
    """Keep a profile just certified, so the same database is recognised next time."""
    if dashboards.profiler_for is None:
        return
    try:
        kept = await dashboards.keep(
            profile, dashboards.profiler_for(gateway, config), datetime.now(UTC), answers, replaces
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
            + (f"'{stored.profile.plan_name}', " if stored.profile.plan_name else "")
            + f"certified by {certification.by} on {certification.at:%Y-%m-%d} "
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
    "--name",
    default="",
    help="What the dashboard is called: tells it from another over the same table",
)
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
@click.option(
    "--change",
    default=None,
    metavar="NAME",
    help="Change what a kept profile's dashboard shows: its answers are given again, "
    "only the menu is asked (names: truejoin profile list)",
)
@click.option(
    "--need",
    default="",
    metavar="TEXT",
    help="What the dashboard should tell, in your own words: the configured model ticks the "
    "menu's lines that say it (settings.dashboards.match_text)",
)
@click.pass_context
def auto(  # noqa: PLR0913
    ctx: click.Context,
    database: str,
    table: str | None,
    output: Path | None,
    lang: str | None,
    by: str | None,
    name: str,
    no_input: bool,
    yes: bool,
    fresh: bool,
    change: str | None,
    need: str,
) -> None:
    """Find what a dashboard could be made from, and draft its profile.

    Reads the database's catalog and asks it for counts and sums; no rows
    are copied. What it cannot tell from the data it asks, with the choices
    and what each comes to. Nothing is published: the result is a profile
    file, certified only if you say so here.
    """
    name = _plan_name(name)  # before a question is answered in vain
    if change and (no_input or yes or table):
        raise click.UsageError("--change asks: it does not go with --no-input, --yes or --table")
    need = need.strip()
    if need and (no_input or yes):
        raise click.UsageError("--need ticks a menu: it does not go with --no-input or --yes")
    if len(need) > MAX_TEXT:
        raise click.UsageError(f"--need takes at most {MAX_TEXT} characters")
    _run(_auto(ctx, database, table, output, lang, by, no_input, yes, fresh, name, change, need))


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
    name: str = "",
    change: str | None = None,
    need: str = "",
) -> None:
    factory = ctx.obj.get("container_factory")
    if factory is None:
        raise click.UsageError("No container factory configured; run through `truejoin`.")
    container: Container = factory(ctx.obj["config_path"])
    dashboards = container.dashboards
    if dashboards is None or dashboards.profiler_for is None:
        raise click.ClickException("This build cannot discover profiles.")
    if need and not container.settings.settings.dashboards.match_text:
        raise click.UsageError("--need is off: set settings.dashboards.match_text")
    try:
        config = container.database(database)
    except DatabaseNotConfiguredError:
        raise click.ClickException(f"Database config '{database}' not found") from None
    dialect = dashboards.dialect_of(config.type)
    pattern = dashboards.patterns["transactions"]
    language = lang or container.settings.settings.i18n.default_language
    languages = tuple(dict.fromkeys((language, "en")))
    changed = _store(ctx).get(change) if change else None
    resumed = None
    if changed is not None:
        dashboards.fits(changed.profile, config.type)
        name, fresh, resumed = name or changed.profile.plan_name, True, Resumed(changed)
    matched: Matched | None = None

    async with container.open_gateway(config) as gateway:
        profiler = dashboards.profiler_for(gateway, config)
        if dashboards.store is not None and not fresh:
            known = await reusable_here(
                dashboards.store, dashboards.compiler, profiler, dialect, pattern.ref
            )
            for reusable in known:
                kept = reusable.stored.profile
                if table is not None and kept.fact.table != table:
                    continue
                if name and kept.plan_name != name:
                    continue  # another dashboard is asked for
                if await _reuse(
                    container, dashboards, database, config, gateway, reusable, output, by, yes,
                    no_input,
                ):  # fmt: skip
                    return
        if yes:
            click.echo("--yes applies to a kept profile whose tables are the same here; none is.")

        def surveyed(found: Survey) -> None:
            click.echo(
                f"{database}: {found.tables_seen} tables, {found.tables_with_rows} with rows. "
                f"What a dashboard could be made from:"
            )
            for note in found.notes:
                click.echo(f"  note: {note}")
            for number, candidate in enumerate(found.candidates, start=1):
                click.echo(f"  {number}. {candidate.table}: {'; '.join(candidate.reasons)}")

        async def pick_table(question: Question) -> list[int] | None:
            if no_input:
                return None
            if resumed is not None and (again := resumed.picked(question)) is not None:
                return again
            number = click.prompt(
                "Which one", type=click.IntRange(1, len(question.choices)), default=1
            )
            return [number - 1]

        async def put(question: Question) -> list[int] | None:
            """Show a question; the answer, or None where nothing is asked."""
            nonlocal matched
            if resumed is not None:
                again = resumed.picked(question)
                if again is not None:
                    said = ", ".join(question.choices[i].label for i in again) or "none"
                    click.echo(f"{question.ask} {said}")
                    return again
                if question.about == "menu":
                    question = replace(question, assumed=resumed.ticked(question))
            if need and question.about == "menu":
                matched = await _match(container, question, need)
                if matched is not None and matched.picked:
                    question = replace(question, assumed=matched.picked)
            click.echo(f"\n{question.ask}")
            for note in question.notes:
                click.echo(f"  note: {note}")
            if any(choice.group for choice in question.choices):
                _show_groups(question)
                return None if no_input else _ask(question)
            for number, choice in enumerate(question.choices, start=1):
                effect = f"  ({choice.effect})" if choice.effect else ""
                ticked = "*" if question.several and number - 1 in question.assumed else " "
                click.echo(f" {ticked}{number}. {choice.label}{effect}")
            if no_input:
                return None
            return _ask(question)

        async def ask_again(question: Question, why: str) -> list[int]:
            click.echo(f"  {why}")
            if resumed is not None:
                question = replace(question, assumed=resumed.ticked(question))
            if matched is not None and matched.picked:
                question = replace(question, assumed=matched.picked)
            return _ask(question)

        try:
            found = await discover(
                dashboards, profiler, gateway, pattern=pattern, dialect=dialect,
                languages=languages, ask=put, pick_table=pick_table, ask_again=ask_again,
                table=table, menu=not no_input, surveyed=surveyed,
                catalog=container.repository.load(database),
            )  # fmt: skip
        except DiscoveryError as error:
            raise click.ClickException(str(error)) from None
        if matched is not None:
            found = with_need(found, need, matched.unanswered)
        elif resumed is not None and resumed.need:
            found = with_need(found, resumed.need, resumed.unanswered)
        chosen, profile, report = found.chosen, found.profile.called(name), found.report
        interventions, left_open = found.interventions, found.left_open
        _show_profile(profile, found.notes, found.others)
        click.echo("\nChecks:")
        _show_checks(report)
        _show_open(found.answers)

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
            await _keep(dashboards, profile, gateway, config, found.answers, changed)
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
    if profile.plan is not None and profile.plan.needs:
        click.echo(f"  shows   {', '.join(need.chart_name for need in profile.plan.needs)}")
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
    profile, dropped = await borne_out(dashboards.compiler, gateway, stored.profile.as_draft())
    _show_profile(profile, [f"not shown here, too few periods or values: {d}" for d in dropped])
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


def _plan_name(name: str) -> str:
    try:
        return Plan(name=name).name
    except ValueError:
        raise click.BadParameter(
            "at most 60 characters, and no '#' or '/'", param_hint="--name"
        ) from None


async def _match(container: Container, menu: Question, need: str) -> Matched | None:
    """What the model ticks for ``need``, said part by part; None when it gave no answer."""
    slot = container.settings.settings.llm.resolve("reasoning")
    click.echo(f"\nMatching what you wrote to the menu ({slot.provider} {slot.model})...")
    try:
        async with container.open_model() as model:
            matched = await match(model, menu, need)
    except MatchError as error:
        click.echo(f"  {error} Tick the menu yourself.")
        return None
    except Exception as error:  # no key, no such provider: its words may name either
        click.echo(f"  The model could not be opened ({type(error).__name__}).")
        return None
    for part in matched.parts:
        if part.lines:
            said = ", ".join(f"{i + 1}. {menu.choices[i].label}" for i in part.lines)
            click.echo(f"  {part.part}: {said}")
        else:
            click.echo(f"  {part.part}: not answered, {_why(part.why, part.define)}")
    return matched


def _why(why: str, define: str) -> str:
    return f"it needs a definition: {define}" if define else WHY_SAID[why or "calculation"]


def _show_open(answers: Sequence[Answered]) -> None:
    """What was asked for and is not shown, before anything is certified."""
    for left in (u for a in answers for u in a.unanswered):
        click.echo(f"Not on this dashboard: {left.part} ({_why(left.why, left.define)})")


def _show_groups(question: Question) -> None:
    """A long list, each group a paragraph: what comes ticked is starred."""
    for group in dict.fromkeys(choice.group for choice in question.choices):
        click.echo(f"  {group}")
        lines = [
            f"{'*' if index in question.assumed else ''}{index + 1}. {choice.label}"
            for index, choice in enumerate(question.choices)
            if choice.group == group
        ]
        row = ""
        for line in lines:
            if row and len(row) + len(line) > 90:
                click.echo(f"    {row}")
                row = ""
            row += ("   " if row else "") + line
        click.echo(f"    {row}")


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
            source=work.gateway,
            check=False,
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
    """Stop when a column the profile reads is not what it was when it was certified."""
    if await work.dashboards.changed_since_certified(work.profile, work.gateway, work.config):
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
