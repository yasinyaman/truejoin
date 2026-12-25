"""Rules and presets through the service, the commands and the routes: what is kept is what counts."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.flows.domain.test_rules import PRESETS
from tests.flows.support import Served, load_world
from tests.flows.test_commands import Desk
from truejoin.adapters.inbound.http.app import olap_maskings
from truejoin.adapters.inbound.http.auth import AuthManager
from truejoin.adapters.inbound.http.routes.flows import create_flows_router
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.application.settings import ApiKeyConfig, AuthConfig
from truejoin.domain.flows.flow import FlowError
from truejoin.domain.flows.presets import Preset, Presets
from truejoin.domain.flows.rules import DEFAULTS

JUNE = datetime(2026, 5, 31, 21), datetime(2026, 6, 30, 21)
MAY = datetime(2026, 4, 30, 21), datetime(2026, 5, 31, 21)
SUPPLY = load_world("tedarik").flows["supply-chain"]


class Shelf:
    """Presets by name, which somebody may change."""

    def __init__(self, **presets: dict[str, Any]) -> None:
        self.presets = presets
        self.asked = 0

    def found(self) -> Presets:
        self.asked += 1
        return Presets.gathered([Preset(n, "firm", rules) for n, rules in self.presets.items()])


def with_presets(served: Served, shelf: Shelf) -> Served:
    served.container = replace(served.container, flows=replace(served.flows, presets=shelf))
    return served


@pytest.fixture
def shelf() -> Shelf:
    return Shelf(**{name: dict(rules) for name, rules in PRESETS.items()})


@pytest.fixture
def desk(tmp_path: Path, shelf: Shelf) -> Desk:
    desk = Desk(tmp_path)
    with_presets(desk.served, shelf)
    return desk


def write(desk: Desk, **written: Any) -> None:
    """The supply world's flow with ``rules`` and ``preset`` in its file."""
    text = (Path(__file__).parent / "fixtures/tedarik/flows/supply-chain.yaml").read_text("utf-8")
    said = yaml.safe_dump(written, sort_keys=False) if written else ""
    desk.file.write_text(text + said, encoding="utf-8")


async def said(served: Served, window: tuple[datetime, datetime] = JUNE) -> dict[str, float]:
    """What entered ``delivered`` in a window, and the late share of ``received``."""
    figures = (await served.flows.read("supply-chain", "tedarik", *window)).figures
    share = figures.late["received"].share.value
    return {
        "delivered": float(figures.inflow["delivered"].value or 0),
        "late": round(float(share or 0), 2),
    }


async def test_a_rule_changed_is_served_only_once_it_is_certified(tmp_path) -> None:
    served = Served(tmp_path, "tedarik", least=1)
    await served.flows.certify(SUPPLY, "tedarik", by="ayse")
    before = await said(served)
    changed = SUPPLY.model_copy(update={"rules": {"entry": "last", "grace_days": 2}})
    assert changed.digest != SUPPLY.digest
    # Written, and not certified: the kept one is served, under its own digest.
    assert await said(served) == before
    assert served.flows.kept_as("supply-chain").flow.digest == SUPPLY.digest
    done = await served.flows.certify(changed, "tedarik", by="ayse")
    assert [old.flow.digest for old in done.replaced] == [SUPPLY.digest]
    # By hand.yaml: June's deliveries go from four to two, and P007 is no longer late.
    assert (before, await said(served)) == (
        {"delivered": 4, "late": 0.5},
        {"delivered": 2, "late": 0},
    )
    assert served.flows.kept_as("supply-chain").flow.digest == done.stored.flow.digest
    assert len(list(served.folder.iterdir())) == 1


async def test_a_kept_flow_whose_rules_were_changed_by_hand_is_not_served(tmp_path) -> None:
    served = Served(tmp_path, "tedarik", least=1)
    ruled = SUPPLY.model_copy(update={"rules": {"grace_days": 2}})
    await served.flows.certify(ruled, "tedarik", by="ayse")
    (file,) = served.folder.iterdir()
    file.write_text(file.read_text().replace("grace_days: 2", "grace_days: 5"))
    with pytest.raises(RuntimeError, match="changed by hand"):
        await said(served)


async def test_a_preset_that_changes_changes_no_certified_figure(tmp_path, shelf) -> None:
    served = with_presets(Served(tmp_path, "tedarik", least=1), shelf)
    named = SUPPLY.model_copy(update={"preset": "uretim"})
    await served.flows.certify(named, "tedarik", by="ayse")
    kept = served.flows.kept_as("supply-chain").flow
    assert kept.preset == "uretim"
    assert kept.rules == {**DEFAULTS, "entry": "last", "backdated": "kept", "grace_days": 2}
    may, june = await said(served, MAY), await said(served)
    assert may["late"] == 0.25  # P004 alone, three days late

    shelf.presets["uretim"] = {"grace_days": 5}
    shelf.asked = 0
    assert (await said(served, MAY), await said(served)) == (may, june)
    del shelf.presets["uretim"]
    # Nor does another process that starts today and knows no preset at all.
    again = Served(tmp_path, "tedarik", least=1)
    assert (await said(again, MAY), await said(again)) == (may, june)
    assert shelf.asked == 0  # reading a kept flow looks nothing up

    # Certified again under what the preset says now, it gives other figures.
    shelf.presets["uretim"] = {"grace_days": 5}
    await served.flows.certify(named, "tedarik", by="ayse")
    assert (await said(served, MAY))["late"] == 0


async def test_a_preset_nobody_has_is_refused_when_it_is_checked_and_certified(tmp_path) -> None:
    named = SUPPLY.model_copy(update={"preset": "uretim"})
    bare = Served(tmp_path / "bare", "tedarik")  # as the product is wired today
    empty = with_presets(Served(tmp_path / "empty", "tedarik"), Shelf())
    for served in (bare, empty):
        for ask in (
            served.flows.check(named, "tedarik"),
            served.flows.certify(named, "tedarik", by="a"),
        ):
            with pytest.raises(FlowError, match="no preset called 'uretim'"):
                await ask
        assert served.flows.kept() == [] and served.factory.accounts == []


# -- the commands ----------------------------------------------------------------------


def test_check_uses_the_rules_and_the_file_that_is_shown_certifies_to_the_same(
    desk: Desk, shelf: Shelf
) -> None:
    write(desk, preset="uretim")
    checked = desk.on("check")
    assert checked.exit_code == 0, checked.output
    assert "order_holds [approved]: 1 of " in checked.output
    assert "backdated: kept" in checked.output  # the rules were there when it was checked
    certified = desk.on("certify", "--by", "ayse")
    assert certified.exit_code == 0, certified.output
    digest = desk.served.flows.kept_as("supply-chain").flow.digest
    assert f"({digest})" in checked.output and f"({digest})" in certified.output

    shown = desk.run("show", "supply-chain").output
    said = yaml.safe_load(shown)
    assert said["preset"] == "uretim"
    assert said["rules"] == {**DEFAULTS, **PRESETS["uretim"]}
    # The file it gives is the flow it is, whatever became of the preset.
    shelf.presets["uretim"] = {"days": "calendar"}
    desk.file.write_text(shown)
    assert (
        f"Certified by ayse: supply-chain ({digest})" in desk.on("certify", "--by", "ayse").output
    )


def test_check_says_when_the_rules_are_not_the_certified_ones(desk: Desk, shelf: Shelf) -> None:
    write(desk, preset="uretim")
    assert "certified with" not in desk.on("check").output  # nothing is certified yet
    desk.on("certify", "--by", "ayse")
    assert "certified with" not in desk.on("check").output
    shelf.presets["uretim"] = {"entry": "last", "grace_days": 5}
    (line,) = [one for one in desk.on("check").output.splitlines() if "certified with" in one]
    assert line.strip() == (
        "note  its rules are not those of the certified supply-chain: "
        "backdated dropped (certified with kept), grace_days 5 (certified with 2)"
    )
    # Rules taken out of the file altogether are other rules too.
    write(desk)
    assert "entry first (certified with last)" in desk.on("check").output


def test_a_rule_there_is_none_of_is_one_line_from_the_command(desk: Desk) -> None:
    write(desk, rules={"shared": "undivided"})
    for command in ("check", "certify"):
        refused = desk.on(command)
        assert refused.exit_code == 1 and isinstance(refused.exception, SystemExit)
        assert "rules.shared: 'undivided'" in refused.output
        assert "by_line, equal" in refused.output
    write(desk, preset="metal")
    assert "no preset called 'metal'" in desk.on("check").output


# -- the routes ------------------------------------------------------------------------


async def test_the_route_gives_the_rules_in_force_and_the_presets_name(tmp_path, shelf) -> None:
    served = with_presets(Served(tmp_path, "tedarik", least=1), shelf)
    app = FastAPI()
    keys = [ApiKeyConfig(key="k", name="reader", permissions=["read"])]
    app.include_router(
        create_flows_router(
            served.container,
            AuthManager(AuthConfig(enabled=True, api_keys=keys)),
            "production",
            olap_maskings(served.container),
        )
    )

    def definition() -> dict[str, Any]:
        with TestClient(app) as client:
            answer = client.get("/flows/supply-chain", headers={"X-API-Key": "k"})
        assert answer.status_code == 200, answer.text
        return dict(answer.json()["definition"])

    await served.flows.certify(SUPPLY, "tedarik", by="ayse")
    plain = definition()
    assert plain["rules"] == DEFAULTS and "preset" not in plain
    named = SUPPLY.model_copy(update={"preset": "hizmet", "rules": {"grace_days": 1}})
    await served.flows.certify(named, "tedarik", by="ayse")
    told = definition()
    assert told["rules"] == {**DEFAULTS, "shared": "equal", "grace_days": 1}
    assert told["preset"] == "hizmet"


def test_a_flow_without_rules_is_kept_as_it_was(desk: Desk) -> None:
    write(desk)
    desk.on("certify", "--by", "ayse")
    (file,) = desk.served.folder.iterdir()
    kept = yaml.safe_load(file.read_text())["flow"]
    assert "rules" not in kept and "preset" not in kept
    assert read_flow(desk.file.read_text()).digest == "395c3d32777d"
