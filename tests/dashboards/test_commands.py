"""The profile and dashboard commands, with a stand-in Superset and the world on DuckDB."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from click.testing import CliRunner

from tests.dashboards.fake_superset import FakeSuperset
from tests.dashboards.support import FIXTURES, DuckDbSpeaking, load_world
from truejoin.adapters.inbound.cli import dashboards as cli
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.dashboards.profile_files import read_profile, write_profile
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.superset.bundle import SupersetWriter
from truejoin.application.dashboards.service import Dashboards
from truejoin.domain.gateway.errors import DatabaseNotConfiguredError


class Gateway:
    """The world on DuckDB, with the two catalog questions the commands ask."""

    def __init__(self, world: Any, speaking: DuckDbSpeaking) -> None:
        self._world, self._speaking = world, speaking

    async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
        return await self._speaking.execute_query(query, params)

    async def get_tables(self) -> list[str]:
        return list(self._world.tables)

    async def get_table_schema(self, table: str) -> dict[str, Any]:
        rows = self._speaking._connection.execute(f'DESCRIBE "{table}"').fetchall()
        keys = [row[0] for row in rows if row[3] == "PRI"]
        return {
            "columns": [{"name": row[0]} for row in rows],
            "primary_key": keys[0] if len(keys) == 1 else (keys or None),
        }


class Stage:
    def __init__(self, tmp_path: Path, *, superset: bool = True) -> None:
        self.world = load_world("odoo")
        self.speaking = DuckDbSpeaking.holding(self.world)
        self.server = FakeSuperset(self.speaking)
        self.events: list[Any] = []
        self.file = tmp_path / "sales.yaml"
        self.file.write_text((FIXTURES / "odoo" / "profile.yaml").read_text(encoding="utf-8"))
        stage = self

        @asynccontextmanager
        async def open_gateway(config: Any):
            yield Gateway(stage.world, stage.speaking)

        def database(name: str) -> Any:
            if name != "erp":
                raise DatabaseNotConfiguredError(name)
            return SimpleNamespace(name="erp", type="postgresql")

        self.container = SimpleNamespace(
            dashboards=Dashboards(
                compiler=SqlglotDatasetCompiler(),
                writer=SupersetWriter(),
                patterns=builtin_patterns(),
                read_profile=read_profile,
                write_profile=write_profile,
                host_factory=self.server.host if superset else None,
                connection_for={"erp": "main"}.get,
            ),
            database=database,
            open_gateway=open_gateway,
            audit=SimpleNamespace(record=self.events.append),
            settings=SimpleNamespace(
                settings=SimpleNamespace(i18n=SimpleNamespace(default_language="tr"))
            ),
        )

    def run(self, group: Any, *args: str, file: Path | None = None, input: str | None = None):
        command = [args[0], "-d", "erp", "-f", str(file or self.file), *args[1:]]
        return CliRunner().invoke(
            group, command, obj={"container_factory": lambda path: self.container}, input=input
        )

    def certify(self) -> None:
        assert self.run(cli.profile, "certify", "--by", "ayse").exit_code == 0


@pytest.fixture
def stage(tmp_path: Path) -> Stage:
    return Stage(tmp_path)


# -- profile ---------------------------------------------------------------------


def test_check_says_what_it_found_and_changes_nothing(stage: Stage) -> None:
    before = stage.file.read_text()
    result = stage.run(cli.profile, "check")

    assert result.exit_code == 0, result.output
    assert "draft, transactions@0.1.0 on erp" in result.output
    assert "ok    header_matches_lines: The lines add up to their documents" in result.output
    assert "WARN  label_nulls [dimension_2]: 1 of 6 rows have no dimension_2" in result.output
    assert "not drawn: kpi_total_3 (no measure_3)" in result.output
    assert "Nothing stops it (1 warning(s))." in result.output
    assert stage.file.read_text() == before and stage.events == []


def test_check_fails_on_a_stop(stage: Stage, tmp_path: Path) -> None:
    wrong = tmp_path / "wrong.yaml"
    wrong.write_text(
        stage.file.read_text().replace(
            "l.price_subtotal / COALESCE(NULLIF(s.currency_rate, 0), 1)", "l.price_subtotal"
        )
    )
    result = stage.run(cli.profile, "check", file=wrong)

    assert result.exit_code == 1
    assert "STOP  header_matches_lines: The lines add up to 2100" in result.output
    assert "1 check(s) say stop." in result.output


def test_certify_writes_the_certification_into_the_file(stage: Stage) -> None:
    result = stage.run(cli.profile, "certify", "--by", "ayse")

    assert result.exit_code == 0, result.output
    profile = read_profile(stage.file.read_text())
    assert profile.status == "certified" and profile.certification.by == "ayse"
    assert f"Certified by ayse: {stage.file} ({profile.digest})" in result.output
    assert len(profile.digest) == 12 and ":" not in profile.digest
    (event,) = stage.events
    assert (event.action, event.database, event.table) == ("update", "erp", "sale_order_line")
    assert event.change == f"profile certify {profile.digest}"


def test_certify_refuses_a_stop_until_it_is_accepted_by_name(stage: Stage, tmp_path: Path) -> None:
    wrong = tmp_path / "wrong.yaml"
    wrong.write_text(
        stage.file.read_text().replace(
            "l.price_subtotal / COALESCE(NULLIF(s.currency_rate, 0), 1)", "l.price_subtotal"
        )
    )
    refused = stage.run(cli.profile, "certify", file=wrong)
    assert refused.exit_code == 1
    assert "Not certified: header_matches_lines." in refused.output
    assert read_profile(wrong.read_text()).status == "draft" and stage.events == []

    out = tmp_path / "accepted.yaml"
    accepted = stage.run(
        cli.profile, "certify", "--accept", "header_matches_lines", "-o", str(out), file=wrong
    )
    assert accepted.exit_code == 0, accepted.output
    assert "acpt  header_matches_lines" in accepted.output
    assert read_profile(out.read_text()).certification.accepted == ("header_matches_lines",)
    assert read_profile(wrong.read_text()).status == "draft"  # -o left the source alone

    # What was accepted when certifying is not asked again when publishing.
    published = stage.run(cli.dashboard, "publish", file=out)
    assert published.exit_code == 0, published.output
    assert "total_1=2,100" in published.output


def test_an_edit_after_certifying_makes_it_a_draft_again(stage: Stage) -> None:
    stage.certify()
    stage.file.write_text(stage.file.read_text().replace("s.state = 'sale'", "s.state = 'draft'"))
    result = stage.run(cli.dashboard, "publish")

    assert result.exit_code == 1 and "The profile is a draft" in result.output
    assert stage.server.imports == 0


# -- dashboard -------------------------------------------------------------------


def test_publish_then_status_then_unpublish(stage: Stage) -> None:
    stage.certify()
    published = stage.run(cli.dashboard, "publish")

    assert published.exit_code == 0, published.output
    assert (
        "Published: http://superset.test/superset/dashboard/tj-transactions-sale-order-line-"
        in (published.output)
    )
    assert (
        "Charts: 9; totals as at the source: total_1=6,000, total_2=13, rows=6" in published.output
    )
    assert "warning: label_nulls" in published.output
    assert next(iter(stage.server.dashboards.values()))["dashboard_title"] == (
        "İşlemler · sale_order_line"
    )
    assert stage.events[-1].action == "create"
    assert stage.events[-1].change.startswith("dashboard publish http://superset.test/")

    again = stage.run(cli.dashboard, "publish")
    assert again.exit_code == 0 and "Updated: " in again.output
    assert stage.events[-1].action == "update"

    status = stage.run(cli.dashboard, "status")
    assert status.exit_code == 0, status.output
    assert "Profile: certified" in status.output
    assert "Connection: main (postgresql), read as bi_ro" in status.output
    assert "In Superset: published, as it was left" in status.output
    assert "would rewrite" not in status.output

    removed = stage.run(cli.dashboard, "unpublish", input="y\n")
    assert removed.exit_code == 0 and "Removed." in removed.output
    assert not stage.server.dashboards and stage.events[-1].action == "delete"
    assert "Nothing to remove" in stage.run(cli.dashboard, "unpublish", "--yes").output


def test_unpublish_asks_first(stage: Stage) -> None:
    stage.certify()
    stage.run(cli.dashboard, "publish")
    result = stage.run(cli.dashboard, "unpublish", input="n\n")
    assert result.exit_code == 1 and len(stage.server.dashboards) == 1


def test_a_dry_run_writes_nothing_and_lists_the_grants(stage: Stage) -> None:
    stage.certify()
    result = stage.run(cli.dashboard, "publish", "--dry-run")

    assert result.exit_code == 0, result.output
    assert "In Superset: not published yet" in result.output
    assert 'GRANT SELECT ON "sale_order_line" TO "bi_ro";' in result.output
    assert "Dry run: nothing was written." in result.output
    assert stage.server.imports == 0 and len(stage.events) == 1  # the certification only


def test_a_change_made_in_superset_stops_publish_and_is_listed(stage: Stage) -> None:
    stage.certify()
    stage.run(cli.dashboard, "publish")
    stage.server.chart_titled("Satır")["slice_name"] = "Elle"

    stopped = stage.run(cli.dashboard, "publish")
    assert stopped.exit_code == 1
    assert "Not published: the dashboard was changed in Superset." in stopped.output
    assert "- chart 'Elle' was changed" in stopped.output
    assert "--force" in stopped.output and "--copy NAME" in stopped.output

    status = stage.run(cli.dashboard, "status")
    assert "published, and changed there since:" in status.output
    assert "Publishing now would rewrite: Elle" in status.output
    assert stage.run(cli.dashboard, "publish", "--dry-run").exit_code == 1

    assert stage.run(cli.dashboard, "publish", "--force").exit_code == 0
    copy = stage.run(cli.dashboard, "publish", "--copy", "ikinci")
    assert copy.exit_code == 0 and len(stage.server.dashboards) == 2


def test_a_draft_is_published_only_when_asked(stage: Stage) -> None:
    assert stage.run(cli.dashboard, "publish").exit_code == 1
    result = stage.run(cli.dashboard, "publish", "--draft", "--lang", "en", "--title", "Sales")

    assert result.exit_code == 0, result.output
    assert "warning: published from a draft" in result.output
    assert next(iter(stage.server.dashboards.values()))["dashboard_title"] == "Sales"


def test_access_denied_prints_what_to_grant(stage: Stage) -> None:
    stage.certify()
    stage.server.deny = "permission denied for table sale_order"
    result = stage.run(cli.dashboard, "publish")

    assert result.exit_code == 1
    assert "permission denied" in result.output and "Nothing was left" in result.output
    assert 'GRANT SELECT ON "crm_team" TO "bi_ro";' in result.output
    assert not stage.server.dashboards


def test_connection_can_be_named(stage: Stage) -> None:
    stage.certify()
    result = stage.run(cli.dashboard, "publish", "--connection", "nope")
    assert result.exit_code == 1 and "no connection named 'nope'" in result.output


# -- what can go wrong before any of it ----------------------------------------------


def test_without_superset_the_profile_commands_still_work(tmp_path: Path) -> None:
    stage = Stage(tmp_path, superset=False)
    assert stage.run(cli.profile, "check").exit_code == 0
    result = stage.run(cli.dashboard, "status")
    assert result.exit_code == 1 and "No Superset is configured: set superset.url" in result.output


def test_errors_are_one_line(stage: Stage, tmp_path: Path) -> None:
    unknown = CliRunner().invoke(
        cli.profile,
        ["check", "-d", "nope", "-f", str(stage.file)],
        obj={"container_factory": lambda path: stage.container},
    )
    assert unknown.exit_code == 1 and "Database config 'nope' not found" in unknown.output

    for text, said in (
        (stage.file.read_text().replace("dialect: postgres", "dialect: mysql"),
         "written for mysql and the database is postgresql"),
        (stage.file.read_text().replace("transactions@0.1.0", "transactions@9.0.0"),
         "this build has: transactions@0.1.0"),
        (stage.file.read_text().replace("table: crm_team", "table: no_such_table"),
         "no_such_table"),
        (stage.file.read_text().replace("l.product_uom_qty", "l.no_such_column"),
         "no_such_column"),
        (stage.file.read_text().replace("l.product_uom_qty", "pg_read_file('/etc/passwd')"),
         "roles.measure_2"),
        ("{not: a profile", "wrong.yaml"),
    ):  # fmt: skip
        wrong = tmp_path / "wrong.yaml"
        wrong.write_text(text)
        result = stage.run(cli.profile, "check", file=wrong)
        assert result.exit_code == 1, said
        assert said in result.output, result.output
        assert "Traceback" not in result.output

    assert CliRunner().invoke(cli.profile, ["check", "-d", "erp", "-f", "/no/such"]).exit_code == 2


def test_the_commands_are_on_the_truejoin_command() -> None:
    from truejoin.adapters.inbound.cli.main import main

    listed = CliRunner().invoke(main, ["--help"]).output
    assert "profile" in listed and "dashboard" in listed
    helped = CliRunner().invoke(main, ["dashboard", "--help"]).output
    assert "row" in helped and "do not apply" in helped  # who reads the data is said up front
    for name in ("publish", "status", "unpublish"):
        assert name in helped


def test_the_composition_root_wires_superset_only_when_configured() -> None:
    from truejoin.application.settings import Settings
    from truejoin.bootstrap import build_container

    assert build_container(Settings()).dashboards.host_factory is None
    wired = build_container(
        Settings(superset={"url": "https://s.example.com", "username": "a", "password": "b"})
    ).dashboards
    assert wired.host_factory is not None and wired.connection_for("erp") == "erp"
    assert "transactions" in wired.patterns
