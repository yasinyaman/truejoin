"""``truejoin flow``: check, certify, list and show, on the worlds' data on DuckDB."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner, Result

from tests.flows.support import FIXTURES, Served
from truejoin.adapters.inbound.cli import flows as cli
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.ports.flow_store import FlowStoreError

FLOWS = FIXTURES / "tedarik" / "flows"


class Desk:
    def __init__(self, folder: Path) -> None:
        self.served = Served(folder, "tedarik")
        self.file = folder / "flow.yaml"
        self.file.write_text((FLOWS / "supply-chain.yaml").read_text(encoding="utf-8"))

    def run(self, *args: str) -> Result:
        factory = {"container_factory": lambda path: self.served.container}
        return CliRunner().invoke(cli.flow, list(args), obj=factory)

    def on(self, command: str, *args: str) -> Result:
        return self.run(command, "-d", "tedarik", "-f", str(self.file), *args)


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def test_check_says_what_it_found_and_changes_nothing(desk: Desk) -> None:
    before = desk.file.read_text()
    said = desk.on("check")
    assert said.exit_code == 0, said.output
    assert "supply-chain, draft, on tedarik" in said.output
    assert "ok    has_objects: 11 objects count, and every stage was entered" in said.output
    assert "info  routes_reach [delivery]" in said.output
    assert "no offset" in said.output and "Nothing stops it (0 warning(s))." in said.output
    assert desk.file.read_text() == before
    assert desk.served.events() == [] and desk.served.flows.kept() == []


def test_the_commands_ask_with_the_read_only_account_when_there_is_one(desk: Desk) -> None:
    desk.served.container.settings.databases[0].readonly_username = "reader"
    assert desk.on("check").exit_code == desk.on("certify").exit_code == 0
    assert desk.served.factory.accounts == ["reader", "reader"]


def test_check_fails_on_a_stop(desk: Desk) -> None:
    desk.served.change("UPDATE purchase_order SET currency = 'XXX' WHERE id = 1")
    said = desk.on("check")
    assert said.exit_code == 1
    assert "STOP  units [amount]: It adds up 2 different units" in said.output
    assert "1 check(s) say stop." in said.output and "XXX" not in said.output


def test_certify_keeps_it_and_records_who_and_what(desk: Desk) -> None:
    before = desk.file.read_text()
    said = desk.on("certify", "--by", "ayse")
    assert said.exit_code == 0, said.output
    digest = read_flow(before).digest
    assert f"Certified by ayse: supply-chain ({digest})" in said.output
    assert desk.file.read_text() == before  # the file is the person's, and may be read-only
    (event,) = desk.served.events()
    assert (event["action"], event["event"]) == ("create", "catalog_change")
    assert event["change"] == f"flow certify {digest}"
    assert (event["flow"], event["database"]) == ("supply-chain", "tedarik")
    assert event["actor"].startswith("cli") and "purchase_order" in event["table"]

    desk.file.write_text(before.replace("expr: amount_total", "expr: amount_total * 1"))
    again = desk.on("certify", "--by", "ayse")
    assert f"Replaced: supply-chain ({digest})" in again.output
    new = read_flow(desk.file.read_text()).digest
    event = desk.served.events()[-1]
    assert event["change"] == f"flow certify {new} replacing {digest}"
    assert event["action"] == "update"
    assert "cancel" not in str(desk.served.events())


def test_certify_that_cannot_finish_says_it_is_kept_and_what_is_not_done(
    desk: Desk, monkeypatch
) -> None:
    desk.on("certify", "--by", "ayse")
    old = read_flow(desk.file.read_text()).digest

    def refuse(self: FileFlowStore, name: str) -> bool:
        raise FlowStoreError(f"'{name}' could not be removed: Permission denied")

    monkeypatch.setattr(FileFlowStore, "remove", refuse)
    desk.file.write_text(
        desk.file.read_text().replace("expr: amount_total", "expr: amount_total * 1")
    )
    new = read_flow(desk.file.read_text()).digest
    said = desk.on("certify", "--by", "ayse")
    assert f"Certified by ayse: supply-chain ({new})" in said.output
    assert f"Not finished: supply-chain ({old}) is still in the folder" in said.output
    assert "Permission denied" in said.output
    assert said.exit_code == 1 and isinstance(said.exception, SystemExit)
    assert desk.served.flows.kept_as("supply-chain").flow.digest == new
    # What is served changed, so the trail says so, and which step failed.
    event = desk.served.events()[-1]
    assert event["change"] == (
        f"flow certify {new} replacing {old}, not finished: remove (FlowStoreError)"
    )
    assert (event["action"], event["flow"]) == ("update", "supply-chain")


def test_certify_is_recorded_before_anything_is_said_of_it(desk: Desk, monkeypatch) -> None:
    def closed(*args: object) -> None:  # whoever was reading the output has gone
        raise BrokenPipeError

    monkeypatch.setattr(cli, "_show", closed)
    assert desk.on("certify", "--by", "ayse").exit_code != 0
    assert [event["flow"] for event in desk.served.events()] == ["supply-chain"]


def test_certify_without_a_login_name_ends_in_no_traceback(desk: Desk, monkeypatch) -> None:
    def nobody() -> str:
        raise OSError("No username set in the environment")

    monkeypatch.setattr(cli.getpass, "getuser", nobody)
    said = desk.on("certify")
    assert said.exit_code == 0, said.output
    assert "Certified by cli: supply-chain" in said.output
    assert desk.served.events()[-1]["actor"] == "cli"


def test_certify_refuses_a_stop_until_it_is_accepted_by_name(desk: Desk) -> None:
    desk.served.change("UPDATE purchase_order SET currency = 'XXX' WHERE id = 1")
    refused = desk.on("certify")
    assert refused.exit_code == 1
    assert "Not certified: units." in refused.output and "--accept units" in refused.output
    assert desk.served.flows.kept() == [] and desk.served.events() == []
    unknown = desk.on("certify", "--accept", "unit")
    assert unknown.exit_code == 2 and "unit" in unknown.output
    accepted = desk.on("certify", "--accept", "units")
    assert accepted.exit_code == 0, accepted.output
    assert "acpt  units" in accepted.output


def test_a_line_that_names_two_orders_is_refused_until_it_is_accepted(desk: Desk) -> None:
    # Receipts tied to orders by lines that carry the order's name.
    text = desk.file.read_text()
    match = "{from: receipt, to: order, match: {purchase_id: id}, evidence: schema}"
    lines = "{table: mrp_workorder, from: {production_id: id}, to: {name: name}}"
    assert match in text
    desk.file.write_text(text.replace(match, f"{{from: receipt, to: order, through: {lines}}}"))
    desk.served.change("INSERT INTO mrp_workorder VALUES (900, 1, 'P001', 'done')")
    said = desk.on("check")
    assert said.exit_code == 0 and "ok    lines_name_one [receipt_of_order]" in said.output

    # One that was cancelled does not count, and is given nothing.
    again = "INSERT INTO purchase_order (id, name, state) VALUES ({}, 'P001', '{}')"
    desk.served.change(again.format(900, "cancel"))
    assert desk.on("check").exit_code == 0

    desk.served.change(again.format(901, "purchase"))
    refused = desk.on("certify")
    assert refused.exit_code == 1 and "STOP  lines_name_one [receipt_of_order]" in refused.output
    assert "Not certified: lines_name_one." in refused.output
    assert "--accept lines_name_one" in refused.output and desk.served.flows.kept() == []
    another = desk.on("certify", "--accept", "link_fans")
    assert another.exit_code == 1 and desk.served.flows.kept() == []

    accepted = desk.on("certify", "--accept", "lines_name_one")
    assert accepted.exit_code == 0, accepted.output
    assert "acpt  lines_name_one [receipt_of_order]" in accepted.output
    kept = desk.served.flows.kept_as("supply-chain").flow
    assert kept.certification is not None and kept.certification.accepted == ("lines_name_one",)


def test_a_check_that_could_not_be_asked_is_not_offered_for_accepting(desk: Desk) -> None:
    async def broken(statement: str) -> None:
        if "COUNT(DISTINCT" in statement:
            raise RuntimeError("the row 4711 is broken")

    desk.served.factory.before = broken
    refused = desk.on("certify", "--accept", "units")
    assert refused.exit_code == 1 and "STOP  units" in refused.output
    assert "not answered" in refused.output and "--accept" not in refused.output
    assert "4711" not in refused.output


def test_list_and_show(desk: Desk) -> None:
    assert "No flow is kept yet." in desk.run("list").output
    desk.on("certify", "--by", "ayse")
    (line,) = desk.run("list").output.splitlines()
    assert line.startswith("supply-chain  follows purchase_order (postgres), 7 stages")
    assert "certified by ayse on " in line
    shown = desk.run("show", "supply-chain")
    assert shown.exit_code == 0
    assert read_flow(shown.output).status == "certified"
    assert desk.run("show", "nope").exit_code == 1

    (file,) = desk.served.folder.glob("*.yaml")
    file.write_text(file.read_text().replace("state <> 'cancel'", "state = 'done'"))
    assert "supply-chain: changed by hand" in desk.run("list").output
    refused = desk.run("show", "supply-chain")
    assert refused.exit_code == 1 and "by hand" in refused.output


def test_what_it_cannot_do_is_one_line_and_no_traceback(desk: Desk) -> None:
    nowhere = desk.run("check", "-d", "nope", "-f", str(desk.file))
    assert nowhere.exit_code == 1 and "'nope' not found" in nowhere.output
    desk.file.write_text("format: other")
    for wrong in (desk.on("check"), desk.on("certify")):
        assert wrong.exit_code == 1 and "Error: " in wrong.output
        assert isinstance(wrong.exception, SystemExit)
