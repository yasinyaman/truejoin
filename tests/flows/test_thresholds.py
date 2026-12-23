"""The shares from which a check says warn and stop: settings, held to ``hand.yaml``."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tests.flows.adapters.test_preset_files import HAND
from tests.flows.support import Served
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.application.settings import FlowsConfig, Settings
from truejoin.domain.flows import checks
from truejoin.domain.flows.checks import CheckResult, Shares

PURE = HAND["thresholds"]["pure"]
WORLD = HAND["thresholds"]["world"]


def shares(warn: float, stop: float) -> Shares:
    return Shares(Decimal(str(warn)), Decimal(str(stop)))


def graded(check: str, part: float, whole: float, given: Shares) -> CheckResult:
    if check == "order_holds":
        return checks.order_holds("s", int(whole), int(part), shares=given)
    if check == "nobodys":
        return checks.nobodys("m", Decimal(str(part)), Decimal(str(whole)), given)
    return checks.undated("s", int(part), int(whole), given)


def test_there_are_nineteen_gradings() -> None:
    assert len(PURE) == 19


@pytest.mark.parametrize(("asked", "says"), PURE, ids=str)
def test_a_share_is_graded_as_written_by_hand(asked, says) -> None:
    check, part, whole, warn, stop = asked
    assert graded(check, part, whole, shares(warn, stop)).outcome == says


def test_the_clock_is_graded_by_them_too() -> None:
    assert checks.clock_shift(1, 10, 60, shares(0.1, 0.5)).outcome == "warn"
    assert checks.clock_shift(1, 10, 60).outcome == "info"


#: Every grading of ``order_holds`` in ``hand.yaml``, and those the trial of 2026-12-23 ran.
KEPT = [
    *((asked[1:], says) for asked, says in PURE if asked[0] == "order_holds"),
    ((8, 8, 0.2, 0.5), "stop"), ((7, 11, 0.2, 0.5), "stop"), ((4, 8, 0.2, 0.5), "stop"),
    ((2, 10, 0.2, 0.5), "warn"), ((1, 8, 0.2, 0.5), "info"), ((0, 11, 0.2, 0.5), "pass"),
    ((9, 10, 0.01, 0.01), "stop"),
]  # fmt: skip


@pytest.mark.parametrize(("asked", "says"), KEPT, ids=str)
def test_entries_that_are_kept_are_graded_like_those_that_are_dropped(asked, says) -> None:
    part, whole, warn, stop = asked
    kept, dropped = (
        checks.order_holds("s", int(whole), int(part), kept=kept, shares=shares(warn, stop))
        for kept in (True, False)
    )
    assert kept.outcome == dropped.outcome == says
    # Only the sentence differs, and only where something goes backwards.
    assert (kept.message == dropped.message) == (part == 0)
    assert ("backdated: kept" in kept.message) == (part > 0)


@pytest.mark.parametrize("name", ["warn_share", "stop_share"])
@pytest.mark.parametrize("value", [True, False])
def test_true_and_false_are_no_share(name, value) -> None:
    given = {"warn_share": 0.2, "stop_share": 1, name: value}
    with pytest.raises(ValidationError, match="not true or false") as refused:
        Settings.model_validate({"settings": {"flows": {"checks": given}}})
    (error,) = refused.value.errors()
    assert error["loc"] == ("settings", "flows", "checks", name)


def test_a_number_written_as_text_is_the_number_as_before() -> None:
    config = FlowsConfig.model_validate({"checks": {"warn_share": "0.25", "stop_share": "1"}})
    assert (config.checks.warn_share, config.checks.stop_share) == (0.25, 1.0)


NO_NUMBER = [[float("nan"), 0.5], [0.2, float("nan")], [0.2, float("inf")]]


@pytest.mark.parametrize("pair", [*HAND["thresholds"]["refused"], *NO_NUMBER], ids=str)
def test_a_pair_that_is_none_is_refused_where_settings_are_read(pair) -> None:
    warn, stop = pair
    with pytest.raises(ValueError, match="warn_share"):
        shares(warn, stop)
    with pytest.raises(ValidationError, match="0 < warn_share <= stop_share <= 1"):
        Settings.model_validate(
            {"settings": {"flows": {"checks": {"warn_share": warn, "stop_share": stop}}}}
        )


@pytest.mark.parametrize("pair", HAND["thresholds"]["accepted"], ids=str)
def test_a_pair_that_is_one_is_taken(pair) -> None:
    warn, stop = pair
    config = FlowsConfig.model_validate({"checks": {"warn_share": warn, "stop_share": stop}})
    assert (config.checks.warn_share, config.checks.stop_share) == (warn, stop)


def test_what_is_not_said_is_what_it_was() -> None:
    config = FlowsConfig().checks
    assert (config.warn_share, config.stop_share) == (0.2, 0.5)
    assert Shares() == shares(0.2, 0.5)


async def says(folder: Path, warn: float, stop: float) -> tuple[Any, dict[str, str]]:
    """What the service, set up with a pair, says of ``approved`` and of everything else."""
    served = Served(folder, "tedarik", checks={"warn_share": warn, "stop_share": stop})
    report = (await served.flows.check(served.world.flow, "tedarik")).report
    (approved,) = [
        r for r in report.results if (r.name, r.subject) == ("order_holds", WORLD["stage"])
    ]
    others = {f"{r.name}:{r.subject}": r.outcome for r in report.results if r is not approved}
    return approved, others


async def test_the_supply_world_is_graded_as_written_by_hand(tmp_path) -> None:
    _, usual = await says(tmp_path / "usual", 0.2, 0.5)
    assert len(usual) == 37 and len(WORLD["says"]) == 4
    for number, ((warn, stop), said) in enumerate(WORLD["says"]):
        approved, others = await says(tmp_path / str(number), warn, stop)
        assert (approved.detail["entries"], approved.detail["dropped"]) == (8, 1)
        assert approved.outcome == said, (warn, stop)
        assert others == usual


async def test_every_check_that_weighs_a_share_is_given_them(tmp_path) -> None:
    """Not one of the four is left to the defaults by whoever asks the source."""
    changed: set[str] = set()
    for world in ("tedarik", "musteri"):
        served = Served(tmp_path / world, world)
        if world == "musteri":  # one line that bills no order, and one invoice with no due date
            for statement in (
                """UPDATE "tabSales Invoice Item" SET sales_order = NULL
                WHERE name = (SELECT MIN(name) FROM "tabSales Invoice Item")""",
                """UPDATE "tabSales Invoice" SET due_date = NULL
                WHERE name = (SELECT MIN(name) FROM "tabSales Invoice" WHERE docstatus = 1)""",
            ):
                served.change(statement)
        checker = FlowChecker(SqlglotFlowCheckCompiler())
        said = [
            {
                (r.name, r.subject): r.outcome
                for r in (
                    await checker.check(
                        served.world.flow,
                        served.database,
                        at=datetime(2026, 6, 30, 21),
                        offset_minutes=180,
                        shares=given,
                    )
                ).results
            }
            for given in (shares(1, 1), shares(0.00001, 1))
        ]
        high, low = said
        apart = {key for key in high if high[key] != low[key]}
        assert all((high[key], low[key]) == ("info", "warn") for key in apart)
        changed |= {name for name, _ in apart}
    assert changed == {"order_holds", "nobodys", "undated", "clock_shift"}


async def test_certifying_goes_by_them(tmp_path) -> None:
    from truejoin.application.flows.service import FlowBlockedError

    served = Served(tmp_path, "tedarik", checks={"warn_share": 0.1, "stop_share": 0.125})
    with pytest.raises(FlowBlockedError, match="order_holds"):
        await served.flows.certify(served.world.flow, "tedarik", by="ayse")
    assert served.flows.kept() == []
