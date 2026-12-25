"""Flows from the command line.

    truejoin flow check   -d <database> -f flow.yaml
    truejoin flow certify -d <database> -f flow.yaml [--by NAME] [--accept CHECK ...]
    truejoin flow list
    truejoin flow show <name>
    truejoin flow presets

``-d`` names a database of the configuration: the checks are asked of it. What is
certified is kept (``settings.flows.storage_path``) and served by the server's ``/flows``
routes; the file given here is only read. No output holds a value of a row.
"""

from __future__ import annotations

import asyncio
import getpass
import logging
import sys
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Any

import click

from truejoin.adapters.inbound.http.olap import masked_caller, masking_policy
from truejoin.application.container import Container
from truejoin.application.flows.service import (
    CertifiedFlow,
    Checked,
    FlowBlockedError,
    FlowRefusedError,
    Flows,
    Resolved,
)
from truejoin.domain.dashboards.checks import CheckReport
from truejoin.domain.flows.checks import CHECKS, SHARES, Shares, blocking
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.passed import PassedBy
from truejoin.domain.flows.presets import Presets
from truejoin.domain.flows.rules import counted_by, quoted
from truejoin.domain.gateway.errors import DatabaseNotConfiguredError
from truejoin.domain.governance.access import AccessScope
from truejoin.domain.governance.audit import AuditEvent
from truejoin.domain.governance.masking import CatalogMasking, semantic_types_of
from truejoin.ports.flow_store import FlowStoreError

logger = logging.getLogger(__name__)

_MARKS = {"pass": "ok  ", "info": "info", "warn": "WARN", "stop": "STOP"}

_database = click.option("-d", "--database", required=True, help="Database config name")
_file = click.option(
    "-f",
    "--file",
    "path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="The flow's definition (YAML)",
)


@click.group()
@click.option(
    "-c",
    "--config",
    "config_path",
    envvar="CONFIG_PATH",
    default="config/database.yaml",
    show_default=True,
    type=click.Path(),
    help="Config file (YAML); also read from CONFIG_PATH",
)
@click.pass_context
def flow(ctx: click.Context, config_path: str) -> None:
    """Check and certify a flow: where the objects of a database stand, stage by stage."""
    ctx.obj = {**(ctx.obj or {}), "config_path": config_path}


def _container(ctx: click.Context) -> tuple[Container, Flows]:
    factory = ctx.obj.get("container_factory")
    if factory is None:
        raise click.UsageError("No container factory configured; run through `truejoin`.")
    container: Container = factory(ctx.obj["config_path"])
    if container.flows is None:
        raise click.ClickException("This build has no flows.")
    return container, container.flows


def _run(work: Callable[[], Coroutine[Any, Any, None]], database: str) -> None:
    """Run a command; what it may fail with is said in one line, not a traceback."""
    try:
        asyncio.run(work())
    except DatabaseNotConfiguredError:
        raise click.ClickException(f"Database config '{database}' not found") from None
    # ValueError: a definition that does not hold together, or whose SQL cannot be written.
    except (FlowRefusedError, FlowStoreError, ValueError) as error:
        raise click.ClickException(str(error)) from None


def _show(checked: Checked, accepted: frozenset[str] = frozenset()) -> None:
    by = (
        f"by the clock of {checked.clock.day}"
        if checked.clock
        else "by this server's clock, with no offset to the database's (the definition says none)"
    )
    click.echo(f"  read at {checked.at:%Y-%m-%d %H:%M} {by}")
    report: CheckReport = checked.report
    stopping = blocking(report, accepted)
    for result in report.results:
        taken = result.outcome == "stop" and result not in stopping
        about = f" [{result.subject}]" if result.subject else ""
        mark = "acpt" if taken else _MARKS[result.outcome]
        click.echo(f"  {mark}  {result.name}{about}: {result.message}")


async def _say_masked(container: Container, database: str, flow: Flow) -> None:
    """Say, when it is so, that callers with no role will be refused ``flow``: it reads what
    the approved catalog, as it is now, has masked for them.

    Not a check: it is about who reads and not about the data, stops nothing, and may be
    otherwise tomorrow. The server decides again at every read.
    """
    config, flows = container.settings.settings.masking, container.flows
    if flows is None or not masked_caller(config, ()):
        return
    try:
        labels = semantic_types_of(container.repository.load(database))
    except Exception as error:  # the flow is as it is, whatever became of the catalog
        logger.warning("Could not load the catalog of %s: %s", database, type(error).__name__)
        return
    if not labels:
        return
    masking = CatalogMasking(masking_policy(config), labels)
    nobody = AccessScope(masked=True, masking={database: masking})
    count = len(nobody.masked_of(database, await flows.reads(flow)))
    if count:
        columns = "1 column that is" if count == 1 else f"{count} columns that are"
        click.echo(
            f"  note  it reads {columns} masked for a caller with no role: such callers "
            "will be refused this flow"
        )


def _rules(flow: Flow, sources: Mapping[str, str | None]) -> list[str]:
    """What ``flow`` is counted by, a line for each rule with where it came from."""
    named = f", from preset {flow.preset}" if flow.preset else ""
    return [
        f"counted by these rules{named}:",
        *(
            f"  {name}: {value} ({sources[name] or 'not kept'})"
            for name, value in asdict(flow.counted_by).items()
        ),
    ]


def _places(flow: Flow) -> list[str]:
    """The places the stages of ``flow`` are gathered into, a line for each; none when it
    says none."""
    if not flow.says_places:
        return []
    alone = {stage.id for stage in flow.stages if stage.place is None}
    return [
        "its stages are gathered into these places:",
        *(
            f"  {place}: {'a stage with no place, its own' if place in alone else ', '.join(stages)}"
            for place, stages in flow.places.items()
        ),
    ]


def _goal(flow: Flow) -> list[str]:
    """The stage ``flow`` is there to reach; nothing when it says none."""
    return [] if flow.goal is None else [f"its goal is the stage {flow.goal}"]


def _clock(flow: Flow) -> list[str]:
    """Whose days ``flow`` is counted by; nothing when they are the database's."""
    if flow.clock is None:
        return []
    return [
        f"its days are those of {flow.clock.day}; a column with no time zone is read as "
        f"{flow.clock.columns}"
    ]


def _by_shares(shares: Shares) -> str:
    """From which shares the checks speak, and whether they are the usual ones."""
    if shares == SHARES:
        return f"checked by the default shares: {_from(shares)}"
    return (
        f"checked by shares that are not the default: {_from(shares)} "
        f"(the default: {_from(SHARES)})"
    )


def _from(shares: Shares) -> str:
    return f"WARN from {_number(shares.warn)}, STOP from {_number(shares.stop)}"


def _number(share: Decimal) -> str:
    return f"{share.normalize():f}"


def _say_ruled(flows: Flows, found: Resolved) -> None:
    """Say the rules of ``found`` with where each came from, its places when it says any, its
    goal and its clock when it says one, and the shares when somebody set them: what a person
    goes by when they certify it."""
    flow = found.flow
    for line in [*_rules(flow, found.rules_from), *_places(flow), *_goal(flow), *_clock(flow)]:
        click.echo(f"  {line}")
    if flows.shares != SHARES:
        click.echo(f"  {_by_shares(flows.shares)}")


def _plain(text: str) -> str:
    """Text of a file, or its name, with nothing in it a terminal acts on or cannot print."""
    return text if text.isprintable() else ascii(text)


def _called(flow: Flow) -> str:
    """The name a file gives its flow: as it is, or quoted when it holds what is not to be
    printed as it is."""
    said = quoted(flow.name)
    return flow.name if said == f"'{flow.name}'" else said


def _say_without(flow: Flow, without: str | None) -> None:
    """Say when the preset ``flow`` names cannot be used, and that nothing was taken from it."""
    if without:
        click.echo(
            f"  note  its preset {flow.preset} is not used: {without}. The definition says "
            "every rule itself"
        )


def _say_ruled_otherwise(flows: Flows, flow: Flow) -> None:
    """Say when ``flow`` would be counted by other rules than the certified one of its name,
    or its stages gathered into other places, or that its goal or its clock is another.

    Its file may read as it did: a preset it names may have changed since.
    """
    apart = flows.ruled_otherwise(flow)
    if apart:
        said = ", ".join(
            f"{name} {now} (certified with {was})" for name, (now, was) in apart.items()
        )
        click.echo(f"  note  its rules are not those of the certified {_called(flow)}: {said}")
    kept = flows.gathered_otherwise(flow)
    if kept is not None:
        was = "; ".join(f"{place}: {', '.join(held)}" for place, held in kept.places.items())
        click.echo(
            f"  note  its places are not those of the certified {_called(flow)}: "
            + (f"certified with {was}" if kept.says_places else "that one says none")
        )
    kept = flows.aimed_otherwise(flow)
    if kept is not None:
        click.echo(
            f"  note  its goal is not that of the certified {_called(flow)}: "
            + (f"certified with the stage {kept.goal}" if kept.goal else "that one says none")
        )
    kept = flows.clocked_otherwise(flow)
    if kept is not None:
        click.echo(
            f"  note  its clock is not that of the certified {_called(flow)}, and its figures may "
            "be others: "
            + (f"certified with days of {kept.clock}" if kept.clock else "that one says none")
        )


def _say_drawn_over(flows: Flows, flow: Flow) -> None:
    """Say when ``flow`` draws one stage or place over another. It stops nothing: it is
    display, and is put right on the screen as well as in the file."""
    over = flows.drawn_over(flow)
    if over:
        said = ", ".join(f"{name} over {other}" for name, other in over)
        click.echo(f"  note  where it is drawn, boxes lie over one another: {said}")


@flow.command()
@_database
@_file
@click.pass_context
def check(ctx: click.Context, database: str, path: Path) -> None:
    """Ask the database whether the definition reads it right. Changes nothing.

    No check sees a condition that was never written: read the conditions the report
    lists, and ask what is missing from them.
    """

    async def work() -> None:
        container, flows = _container(ctx)
        found = flows.resolved(flows.read_flow(path.read_text(encoding="utf-8"), str(path)))
        asked = found.flow
        checked = await flows.check(asked, database)
        click.echo(f"{path}: {_called(asked)}, {asked.status}, on {database} ({asked.digest})")
        _say_ruled(flows, found)
        _say_without(asked, found.without)
        _show(checked)
        _say_ruled_otherwise(flows, asked)
        _say_drawn_over(flows, asked)
        await _say_masked(container, database, asked)
        stops = checked.report.stops
        if stops:
            click.echo(f"{len(stops)} check(s) say stop.", err=True)
            sys.exit(1)
        click.echo(f"Nothing stops it ({len(checked.report.warnings)} warning(s)).")

    _run(work, database)


@flow.command()
@_database
@_file
@click.option(
    "--accept",
    multiple=True,
    metavar="CHECK",
    type=click.Choice(CHECKS),
    help="Accept a check that says stop, by name",
)
@click.option("--by", default=None, help="Who certifies (default: the login name, or cli)")
@click.pass_context
def certify(
    ctx: click.Context, database: str, path: Path, accept: tuple[str, ...], by: str | None
) -> None:
    """Certify the definition as it reads now, once its checks pass, and keep it.

    It takes the place of the kept flow of the same name. The file is not changed. First of
    all it says the rules the flow is counted by and the places its stages are gathered into,
    and its goal and clock when it says one, and how they differ from the kept one's.
    """

    async def work() -> None:
        container, flows = _container(ctx)
        found = flows.resolved(flows.read_flow(path.read_text(encoding="utf-8"), str(path)))
        asked = found.flow
        # Before anything is kept: a preset may have changed since the check. What is said
        # here is what is certified, and the presets are not read a second time.
        click.echo(f"{path}: {_plain(asked.name)}, on {database} ({asked.digest})")
        _say_ruled(flows, found)
        _say_without(asked, found.without)
        _say_ruled_otherwise(flows, asked)
        _say_drawn_over(flows, asked)
        who, accepted = by or _login() or "cli", frozenset(accept)
        try:
            done = await flows.certify(found, database, by=who, accepted=accepted)
        except FlowBlockedError as blocked:
            _show(blocked.checked, accepted)
            _say_blocked(blocked)
            sys.exit(1)
        # First of all: what is served has changed, whatever happens to the rest.
        _record(container, database, done)
        _show(done.checked, accepted)
        kept = done.stored.flow
        await _say_masked(container, database, kept)
        click.echo(f"Certified by {who}: {kept.name} ({kept.digest})")
        for old in done.replaced:
            click.echo(f"Replaced: {old.flow.name} ({old.flow.digest})")
        for left in done.unfinished:
            old = left.stored
            click.echo(
                f"Not finished: {old.flow.name} ({old.flow.digest}) is still in the folder: "
                f"{left.why}. The new one is kept and certified; certify it again once the "
                "file can be removed.",
                err=True,
            )
        if done.unfinished:
            sys.exit(1)

    _run(work, database)


def _login() -> str | None:
    """The login name; None in an environment that has none."""
    try:
        return getpass.getuser()
    except Exception:  # OSError or KeyError, by the version of Python
        return None


def _say_blocked(blocked: FlowBlockedError) -> None:
    unanswered = sorted({r.name for r in blocked.blocking if "failed" in r.detail})
    stops = sorted({r.name for r in blocked.blocking if "failed" not in r.detail})
    click.echo(f"Not certified: {', '.join([*stops, *unanswered])}.", err=True)
    if stops:
        accepting = " ".join(f"--accept {name}" for name in stops)
        click.echo(f"Fix the definition, or accept by name: {accepting}", err=True)
    if unanswered:
        click.echo(
            f"The database has not answered {', '.join(unanswered)}: ask again. A check that "
            "was not answered cannot be accepted.",
            err=True,
        )


def _record(container: Container, database: str, done: CertifiedFlow) -> None:
    """Audit what was certified here and what it passed by: names, digests, the rules' and
    the shares' values, never the definition's text or a figure."""
    login = _login()
    certification = done.stored.flow.certification
    accepted = certification.accepted if certification else ()
    kept, old = done.stored.flow, ",".join(one.flow.digest for one in done.replaced)
    failed = ", ".join(dict.fromkeys(f"{left.step} ({left.kind})" for left in done.unfinished))
    container.audit.record(
        AuditEvent(
            action="update" if done.replaced else "create",
            database=database,
            table=",".join(kept.tables),
            actor=f"cli:{login}" if login else "cli",
            change=f"flow certify {kept.digest}"
            + (f" replacing {old}" if old else "")
            + _passed(done.stored.passed_by)
            + (f", clock {kept.clock.day} from {kept.clock.columns}" if kept.clock else "")
            + (f", accepted {' '.join(accepted)}" if accepted else "")
            + (f", not finished: {failed}" if failed else ""),
            flow=kept.name,
        )
    )


def _passed(by: PassedBy | None) -> str:
    """What the trail is told of ``by``: a part for each thing that is not the default."""
    if by is None:
        return ""
    said = [f"preset {by.preset}"] if by.preset else []
    if by.rules:
        said.append("rules " + " ".join(f"{rule}={value}" for rule, value in by.rules.items()))
    if by.shares != SHARES:
        warn, stop = _number(by.shares.warn), _number(by.shares.stop)
        said.append(f"shares warn={warn} stop={stop}")
    return "".join(f", {part}" for part in said)


@flow.command(name="list")
@click.pass_context
def list_flows(ctx: click.Context) -> None:
    """List the certified flows kept on this installation."""
    _, flows = _container(ctx)
    kept, altered = flows.kept(), flows.altered()
    if not kept and not altered:
        click.echo("No flow is kept yet.")
    for stored in kept:
        one = stored.flow
        certification = one.certification
        assert certification is not None  # noqa: S101 - the store keeps certified flows only
        click.echo(
            f"{one.name}  follows {one.objects[one.follows].table} ({one.dialect}), "
            f"{len(one.stages)} stages, certified by {certification.by} on "
            f"{certification.at:%Y-%m-%d} ({one.digest})"
        )
    for stored in altered:
        click.echo(f"{stored.flow.name}: changed by hand since it was certified, not served")


@flow.command()
@click.argument("name")
@click.pass_context
def show(ctx: click.Context, name: str) -> None:
    """Print a certified flow as the file it can be certified from again.

    Above it, as comments, the rules it is counted by and where each came from when it was
    certified, the places its stages are gathered into when it says any, its goal and its
    clock when it says one, the shares its checks went by and the checks that were accepted. The file
    says all six rules itself, so it can be certified again also when the preset it names
    has changed or is gone; each then came from the definition.
    """
    _, flows = _container(ctx)
    try:
        stored = flows.kept_as(name)
    except FlowRefusedError as error:
        raise click.ClickException(str(error)) from None
    kept = stored.flow
    for line in [*_rules(kept, stored.sources), *_places(kept), *_goal(kept), *_clock(kept)]:
        click.echo(f"# {line}")
    if None in stored.sources.values():
        click.echo("# It was certified before where a rule came from was kept.")
    passed, certification = stored.passed_by, stored.flow.certification
    click.echo(f"# {_by_shares(passed.shares) if passed else 'checked by which shares: not kept'}")
    if certification and certification.accepted:
        click.echo(f"# accepted by name: {', '.join(certification.accepted)}")
    click.echo(flows.write_flow(stored.flow), nl=False)


@flow.command(name="presets")
@click.pass_context
def list_presets(ctx: click.Context) -> None:
    """List the presets a definition can name, and the files that give none, each with why.

    The package's, and the firm's own in settings.flows.presets_path. Each with the rules it
    ends with once what it rests on is counted in.
    """
    _, flows = _container(ctx)
    found = Presets() if flows.presets is None else flows.presets.found()
    for name in sorted(found.usable):
        one, chain = found.usable[name], [step.name for step in found.chain(name)]
        resting = f"  {' > '.join(chain)}" if len(chain) > 1 else ""
        title = f"  {_plain(one.title)}" if one.title else ""
        click.echo(f"{name}  ({one.origin}){title}{resting}")
        rules = asdict(counted_by(found.rules_of(name)))
        click.echo(f"  {', '.join(f'{rule}: {value}' for rule, value in rules.items())}")
    for bad in found.refused:
        click.echo(f"cannot be used  {_plain(bad.where)}: {bad.why}")
    usable, refused = len(found.usable), len(found.refused)
    click.echo(
        f"{usable} preset{'' if usable == 1 else 's'} can be used, "
        f"{refused} file{'' if refused == 1 else 's'} cannot."
    )
