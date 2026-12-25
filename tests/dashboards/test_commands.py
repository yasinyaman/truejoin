"""The profile and dashboard commands, with a stand-in Superset and the world on DuckDB."""

from __future__ import annotations

import re
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from click.testing import CliRunner

from tests.dashboards.fake_superset import FakeSuperset
from tests.dashboards.support import FIXTURES, DuckDbSpeaking, load_world
from tests.dashboards.test_choosing import Canned
from truejoin.adapters.inbound.cli import dashboards as cli
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.dashboards.profile_files import read_profile, write_profile
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.superset.bundle import SupersetWriter
from truejoin.application.dashboards.service import Dashboards
from truejoin.application.settings import DashboardsConfig, LLMSlot, LLMTriplet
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

        self.catalog: Any = None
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
            open_model=self.open_model,
            # Truejoin's catalog of the database: none unless a test sets one.
            repository=SimpleNamespace(load=lambda name: self.catalog),
            settings=SimpleNamespace(
                settings=SimpleNamespace(
                    i18n=SimpleNamespace(default_language="tr"),
                    dashboards=DashboardsConfig(match_text=True),
                    llm=LLMTriplet(default=LLMSlot(provider="ollama", model="canned")),
                )
            ),
        )

    #: What the model answers next, for a test that matches a text.
    model_says: str = ""

    @asynccontextmanager
    async def open_model(self):
        yield Canned(self.model_says)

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
    stage.server.chart_titled("Satır sayısı")["slice_name"] = "Elle"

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
    assert "permission denied" in result.output
    assert "Nothing was changed in the BI tool." in result.output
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


# -- dashboard auto ------------------------------------------------------------------


class AutoStage(Stage):
    """The stage with a gateway that answers the catalog questions discovery asks."""

    def __init__(self, tmp_path: Path, world: str = "odoo") -> None:
        super().__init__(tmp_path)
        from tests.dashboards.support import ENGINE_OF, WorldGateway
        from truejoin.adapters.outbound.db.profiler import SqlTableProfiler

        self.world = load_world(world)
        self.gateway = WorldGateway(self.world)
        self.server.database = self.gateway.speaking
        self.out = tmp_path / "found.yaml"
        stage = self

        @asynccontextmanager
        async def open_gateway(config: Any):
            yield stage.gateway

        kind = "postgresql" if world == "odoo" else "mysql"
        self.container.open_gateway = open_gateway
        self.container.database = lambda name: SimpleNamespace(name=name, type=kind)
        self.container.dashboards = Dashboards(
            **{
                **self.container.dashboards.__dict__,
                "profiler_for": lambda gateway, config: SqlTableProfiler(
                    gateway, ENGINE_OF[stage.world.dialect], quote=gateway.quote
                ),
            }
        )

    def auto(self, *args: str, input: str | None = None):
        return CliRunner().invoke(
            cli.dashboard,
            ["auto", "-d", "erp", "-o", str(self.out), *args],
            obj={"container_factory": lambda path: self.container},
            input=input,
        )


def test_auto_finds_asks_shows_and_certifies(tmp_path: Path) -> None:
    stage = AutoStage(tmp_path)
    result = stage.auto(
        "--by", "ayse", input="1\n2\n2\n\ny\n"
    )  # sale; the rate; in lira; breakdowns as ticked; certify

    assert result.exit_code == 0, result.output
    said = result.output
    assert "erp: 8 tables, 8 with rows." in said
    assert "1. sale_order_line: 11 rows; 2 amounts; lines of sale_order (8 rows)" in said
    # Each choice comes with what it does.
    assert "Which values of state count?" in said
    # Six lines of confirmed orders, the two headings already left out: 2,100 before conversion.
    assert "1. sale  (6 rows, comes to 2,100)" in said
    assert "2. divide by currency_rate  (comes to 6,000)" in said
    assert "3. multiply by currency_rate  (comes to 2,002.50)" in said
    # One screen: joins, conditions and roles, each with what it rests on.
    assert "join    sale_order as d on {'id': 'f.order_id'}  [schema]" in said
    assert "rows    f.display_type IS NULL  [data]" in said
    assert "rows    d.state = 'sale'  [human]" in said
    # The rate was applied, so no column says which money it is now: asked, and kept.
    assert "Which currency is Price subtotal in?" in said
    assert (
        "measure_1   f.price_subtotal / COALESCE(NULLIF(d.currency_rate, 0), 1) in 'TRY'  [human]"
        in said
    )
    assert "ok    header_matches_lines" in said
    assert "Certified: " in said and "after 4 answer(s) from you." in said

    profile = read_profile(stage.out.read_text())
    assert profile.status == "certified"
    amount = profile.roles["measure_1"]
    assert amount.unit == "'TRY'" and "in TRY: said when asked" in amount.evidence.note
    assert (profile.certification.by, profile.certification.questions_asked) == ("ayse", 3)
    assert stage.events[-1].change == f"profile certified {profile.digest}"

    # And what it certified publishes the figures worked out by hand.
    published = stage.run(cli.dashboard, "publish", file=stage.out)
    assert published.exit_code == 0, published.output
    assert "total_1=6,000" in published.output and "rows=6" in published.output


def _line(stage: AutoStage, label: str) -> str:
    """The number the menu gives ``label``."""
    said = stage.auto(input="1\n2\n\n1\nn\n").output
    return next(m[1] for m in re.finditer(r"(\d+)\. (.+)", said) if m[2].startswith(label))


def test_auto_changes_a_kept_dashboard_asking_the_menu_only(tmp_path: Path) -> None:
    from truejoin.adapters.outbound.dashboards.profile_store import FileProfileStore

    stage = AutoStage(tmp_path)
    store = FileProfileStore(tmp_path / "kept")
    stage.container.dashboards = Dashboards(
        **{**stage.container.dashboards.__dict__, "store": store}
    )
    share = _line(stage, "Share of Price subtotal by Team")
    assert stage.auto("--by", "ayse", input="1\n2\n2\n\ny\n").exit_code == 0
    (first,) = store.all()

    result = stage.auto("--change", first.name, "--by", "ayse", input=f"1,{share}\ny\n")
    assert result.exit_code == 0, result.output
    assert "Which values of state count? sale" in result.output
    assert "Which currency is Price subtotal in? TRY" in result.output
    (second,) = store.all()  # in the place of the first
    assert second.name != first.name and second.profile.roles["measure_1"].unit == "'TRY'"
    assert [n.chart_name for n in second.profile.plan.needs] == [
        "total_total_1", "share_total_1_dimension_1",
    ]  # fmt: skip
    # Enter keeps what it shows now, not the usual dashboard.
    same = stage.auto("--change", second.name, input="\ny\n")
    assert same.exit_code == 0 and store.all()[0].profile.plan == second.profile.plan
    assert stage.auto("--change", second.name, "--no-input").exit_code == 2
    assert stage.auto("--change", "nope").exit_code == 1


def test_auto_without_input_leaves_the_questions_open_and_writes_a_draft(tmp_path: Path) -> None:
    stage = AutoStage(tmp_path)
    result = stage.auto("--no-input")

    assert result.exit_code == 0, result.output
    assert "Left open: rows, measure. Written as a draft." in result.output
    assert "after 0 answer(s) from you." in result.output
    assert result.output.rstrip().endswith(f"-f {stage.out} --draft")
    assert read_profile(stage.out.read_text()).status == "draft"
    assert stage.events[-1].change.startswith("profile drafted ")


def test_auto_lets_the_person_pick_the_breakdowns(tmp_path: Path) -> None:
    stage = AutoStage(tmp_path)
    ticked = stage.auto("--no-input")
    assert "What should the dashboard answer" not in ticked.output  # nothing asked

    share = _line(stage, "Share of Price subtotal by Team")
    picked = stage.auto(
        input=f"1\n2\n\n1,{share}\nn\n"
    )  # sale; the rate; no currency; a total, a share; no certifying
    assert picked.exit_code == 0, picked.output
    said = picked.output
    assert "What should the dashboard answer (at most 12 charts and 4 breakdowns)?" in said
    assert " *1. Price subtotal, in total" in said  # today's dashboard comes ticked
    assert ". Price subtotal, last month against the same month a year before" in said
    assert "fewer than 3 periods by year" in said
    assert "among the rows that count: State." in said
    assert "shows   total_total_1, share_total_1_dimension_1" in said
    profile = read_profile(stage.out.read_text())
    dimensions = [n for n in profile.roles if n.startswith("dimension_")]
    assert dimensions == ["dimension_1"]
    assert profile.roles["dimension_1"].evidence.source == "human"
    # Only the joins something still reads are kept.
    read = " ".join(
        [r.expr for r in profile.roles.values()]
        + [f.expr for f in profile.filters]
        + [v for j in profile.joins for v in j.match.values()]
        + ([profile.header.total] if profile.header else [])
    )
    assert all(f"{join.alias}." in read for join in profile.joins)

    # The first line of each of the five breakdowns.
    one_each = re.findall(r"\*?(\d+)\. Price subtotal by [^,\n]+\n", said)
    assert len(one_each) == 5
    too_many = stage.auto(input="1\n2\n\n" + ",".join(one_each) + "\n0\n1\nn\n")
    assert "At most 4 breakdowns." in too_many.output
    assert "Pick at least one." in too_many.output


def test_auto_ticks_what_the_person_wrote_and_says_what_is_open(tmp_path: Path) -> None:
    stage = AutoStage(tmp_path)
    stage.model_says = (
        '{"parts": [{"part": "toplam ciro", "lines": [1]}, '
        '{"part": "kâr", "lines": [], "why": "not_in_database"}]}'
    )
    found = stage.auto("--need", "toplam ciro ve kâr", input="1\n2\n\n\nn\n")
    assert found.exit_code == 0, found.output
    assert "toplam ciro: 1. Price subtotal, in total" in found.output
    assert "shows   total_total_1\n" in found.output  # Enter took what was ticked for it
    assert "Not on this dashboard: kâr (the database does not hold it)" in found.output

    stage.model_says = "no idea"  # the menu is still there to tick
    by_hand = stage.auto("--need", "ciro", input="1\n2\n\n1\nn\n")
    assert "could not be read" in by_hand.output and "Draft: " in by_hand.output

    assert stage.auto("--need", "x", "--no-input").exit_code == 2
    stage.container.settings.settings.dashboards = DashboardsConfig()
    off = stage.auto("--need", "x")
    assert off.exit_code == 2 and "settings.dashboards.match_text" in off.output


def test_auto_does_not_certify_what_fails_a_check_or_what_is_declined(tmp_path: Path) -> None:
    stage = AutoStage(tmp_path)
    declined = stage.auto(input="1\n2\n\n\nn\n")
    assert declined.exit_code == 0 and "Draft: " in declined.output
    assert read_profile(stage.out.read_text()).status == "draft"

    # Left as it is, an amount in several currencies is stopped by the unit check.
    stopped = stage.auto(input="1\n1\n\n")
    assert "STOP  unit_mixed [measure_1]: measure_1 adds up 3 different units" in stopped.output
    assert "1 check(s) say stop. Written as a draft." in stopped.output
    assert "Certify" not in stopped.output


def test_auto_on_the_other_world_and_with_a_table_named(tmp_path: Path) -> None:
    stage = AutoStage(tmp_path, "erpnext")
    # No key is declared there: which column is the state is asked before its values.
    result = stage.auto("--table", "tabSales Order Item", input="1\n1\n1\n\n\nn\n")

    assert result.exit_code == 0, result.output
    assert "rows    f.parenttype = 'Sales Order'  [reconciliation]" in result.output
    assert "Which values of docstatus count?" in result.output
    assert "are the same amount in two currencies" in result.output
    wrong = stage.auto("--table", "nope")
    assert wrong.exit_code == 1 and "'nope' is not among the candidates above" in wrong.output


def test_auto_answers_are_asked_again_when_they_make_no_sense(tmp_path: Path) -> None:
    stage = AutoStage(tmp_path)
    # Two states count, so whether either takes away from the total is asked last: 0, none.
    result = stage.auto(input="9\nx\n1,2\n2\n0\n\n\nn\n")
    assert result.output.count("Give numbers between 1 and 4.") == 2
    assert "Do rows with any of these take away from the total (returns, credit notes)?" in (
        result.output
    )
    assert "rows    d.state IN (" in result.output
    assert "CASE WHEN" not in result.output


def test_auto_asks_what_hangs_on_what_where_no_key_is_declared(tmp_path: Path) -> None:
    from tests.dashboards.support import ENGINE_OF, KeysHidden
    from truejoin.adapters.outbound.db.profiler import SqlTableProfiler

    stage = AutoStage(tmp_path)
    # No key declared, and order totals that prove nothing about the lines.
    stage.gateway.speaking._run("UPDATE sale_order SET amount_untaxed = amount_untaxed + 7")
    stage.container.dashboards = Dashboards(
        **{
            **stage.container.dashboards.__dict__,
            "profiler_for": lambda gateway, config: KeysHidden(
                SqlTableProfiler(gateway, ENGINE_OF[stage.world.dialect], quote=gateway.quote)
            ),
        }
    )
    # The lines (2nd candidate); of sale_order; the ticked links as they are (Enter), of
    # the one list; the state column; "sale" of its values; the first date; no certifying.
    result = stage.auto(input="2\n1\n\n1\n1\n1\n\nn\n")

    assert result.exit_code == 0, result.output
    out = result.output
    assert "may be lines of sale_order: nothing shows it, you will be asked" in out
    assert "Are the rows of sale_order_line lines of a document?" in out
    assert "sale_order_line and sale_order declare no foreign key." in out
    # Ticked: named after its key.
    assert " *1. product_id of sale_order_line is a product_product" in out
    assert "is a crm_team" in out
    assert "Which of these columns say whether a row counts?" in out
    assert "  1. state of sale_order  (values: sale, cancel, draft, sent)" in out
    assert "Which values of state count?" in out
    written = stage.out.read_text(encoding="utf-8")
    assert "not declared: said when asked" in written  # the order
    assert "not declared: confirmed when asked" in written  # the product
    assert "product_category" in written  # reached through the links one step on
