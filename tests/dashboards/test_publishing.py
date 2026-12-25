"""Publishing: nothing is written until it is safe to, and nobody's work is written over."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from tests.dashboards.fake_superset import FakeSuperset
from tests.dashboards.support import DuckDbSpeaking, load_world
from tests.dashboards.test_checker import changed
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.superset.bundle import SupersetWriter
from truejoin.application.dashboards.publishing import (
    AccessError,
    DriftError,
    Publisher,
    PublishError,
)
from truejoin.domain.dashboards.grants import grants, tables_read
from truejoin.domain.dashboards.profile import Profile
from truejoin.domain.dashboards.seal import drift, seal_of

PATTERN = builtin_patterns()["transactions"]
WHEN = datetime(2026, 12, 19, tzinfo=UTC)


class Setup:
    def __init__(self, world: str = "odoo", backend: str = "postgresql") -> None:
        self.world = load_world(world)
        self.source = DuckDbSpeaking.holding(self.world)
        self.server = FakeSuperset(self.source, backend=backend)
        self.host = self.server.host()
        self.publisher = Publisher(SqlglotDatasetCompiler(), SupersetWriter(), self.host)
        self.profile: Profile = self.world.profile.certify(by="ayse", at=WHEN)

    async def publish(self, profile: Profile | None = None, **options: Any):
        options.setdefault("connection", "main")
        options.setdefault("source", self.source)
        return await self.publisher.publish(PATTERN, profile or self.profile, **options)


@pytest.fixture
def setup() -> Setup:
    return Setup()


# -- the ordinary course -------------------------------------------------------


async def test_a_first_publication(setup: Setup) -> None:
    report = await setup.publish(lang="tr")

    assert report.created and report.charts == 9 and report.removed == ()
    assert report.url.endswith(
        "/superset/dashboard/tj-transactions-sale-order-line-" + report.url[-9:]
    )
    assert report.figures["total_1"] == 6000.0 and report.figures["documents"] == 5
    assert report.compared
    assert report.dropped == {"kpi_total_3": ("measure_3",), "top_dimension_4": ("dimension_4",)}
    assert report.grants[0] == 'GRANT SELECT ON "sale_order_line" TO "bi_ro";'
    assert any("label_nulls" in w for w in report.warnings)
    (board,) = setup.server.dashboards.values()
    assert board["certified_by"] == "Truejoin"


async def test_the_currency_is_read_from_the_rows_and_held() -> None:
    setup = Setup("erpnext", backend="mysql")
    profile = changed(setup.world.profile, roles__measure_1__unit="'TRY'").certify(
        by="ayse", at=WHEN
    )
    await setup.publish(profile)
    (dataset,) = setup.server.datasets.values()
    lira = {"symbol": "TRY", "symbolPosition": "prefix"}
    held = {m["metric_name"]: m.get("currency") for m in dataset["metrics"]}
    assert held["total_1"] == lira and held["documents"] is None

    # Only looking asks for it too: an unchanged dashboard is not one to rewrite.
    ask = {"connection": "main", "source": setup.source, "check": False}
    assert (await setup.publisher.plan(PATTERN, profile, **ask)).changes == ()
    next(m for m in dataset["metrics"] if m["metric_name"] == "total_1")["currency"] = None
    assert (await setup.publisher.plan(PATTERN, profile, **ask)).differences


async def test_publishing_again_changes_nothing_and_finds_no_drift(setup: Setup) -> None:
    first = await setup.publish()
    ids = {u: c["id"] for u, c in setup.server.charts.items()}
    second = await setup.publish()

    assert not second.created and second.url == first.url and second.removed == ()
    assert {u: c["id"] for u, c in setup.server.charts.items()} == ids
    assert len(setup.server.dashboards) == 1 and len(setup.server.datasets) == 1


async def test_a_dashboard_not_named_again_keeps_the_title_it_has(setup: Setup) -> None:
    await setup.publish(title="Sales, weekly")
    await setup.publish()
    (board,) = setup.server.dashboards.values()
    assert board["dashboard_title"] == "Sales, weekly"
    await setup.publish(title="Sales")
    (board,) = setup.server.dashboards.values()
    assert board["dashboard_title"] == "Sales"


async def test_the_source_is_asked_in_aggregates_only(setup: Setup) -> None:
    asked: list[str] = []
    inner = setup.source

    class Counting:
        async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
            asked.append(query)
            rows = await inner.execute_query(query, params)
            assert len(rows) == 1
            return rows

    setup.server.database = inner
    await setup.publish(source=Counting())
    assert len(asked) == 4  # three checks and the comparison


# -- drift -------------------------------------------------------------------------


async def test_a_chart_edited_in_superset_stops_the_next_publication(setup: Setup) -> None:
    await setup.publish()
    setup.server.chart_titled("Revenue over time")["params"]["time_grain_sqla"] = "P1D"
    imports = setup.server.imports

    with pytest.raises(DriftError) as stopped:
        await setup.publish()

    assert stopped.value.differences == ("chart 'Revenue over time' was changed",)
    assert "force" in str(stopped.value) and "copy" in str(stopped.value)
    assert setup.server.imports == imports  # nothing was written
    assert setup.server.chart_titled("Revenue over time")["params"]["time_grain_sqla"] == "P1D"


async def test_force_writes_over_the_edit(setup: Setup) -> None:
    await setup.publish()
    setup.server.chart_titled("Revenue over time")["params"]["time_grain_sqla"] = "P1D"

    await setup.publish(force=True)

    assert setup.server.chart_titled("Revenue over time")["params"]["time_grain_sqla"] == "P1W"
    await setup.publish()  # and the seal is whole again


async def test_every_kind_of_edit_is_named(setup: Setup) -> None:
    await setup.publish()
    server = setup.server
    (board,) = server.dashboards.values()
    (dataset,) = server.datasets.values()
    board["dashboard_title"] = "Renamed by hand"
    dataset["metrics"][0]["expression"] = 'SUM("measure_1") * 2'
    server.charts["theirs"] = {
        "id": 999, "slice_name": "Mine", "viz_type": "table", "params": {},
        "dataset_uuid": dataset["uuid"],
    }  # fmt: skip
    board["charts"].add("theirs")
    gone = server.chart_titled("Number of Rows")
    del server.charts[gone["uuid"]]
    board["charts"].discard(gone["uuid"])

    with pytest.raises(DriftError) as stopped:
        await setup.publish()

    said = stopped.value.differences
    assert "chart 'Mine' was added" in said
    assert "dashboard 'Renamed by hand' was changed" in said
    assert any(d.startswith("dataset ") and d.endswith("was changed") for d in said)
    assert any(d.startswith("chart/") and d.endswith("was removed") for d in said)
    assert len(said) == 4


async def test_a_dashboard_whose_seal_is_gone_is_not_written_over(setup: Setup) -> None:
    await setup.publish()
    next(iter(setup.server.datasets.values()))["extra"] = {}

    with pytest.raises(DriftError, match="carries no seal"):
        await setup.publish()


async def test_a_copy_stands_beside_the_edited_one(setup: Setup) -> None:
    first = await setup.publish()
    setup.server.chart_titled("Number of Rows")["slice_name"] = "Line count"

    copy = await setup.publish(copy="second")

    assert copy.created and copy.url != first.url
    assert len(setup.server.dashboards) == 2
    assert setup.server.chart_titled("Line count")  # the edited one is as it was


# -- leftovers ---------------------------------------------------------------------


async def test_a_chart_the_profile_no_longer_draws_is_removed(setup: Setup) -> None:
    await setup.publish()
    without = changed(setup.profile, roles__dimension_3=None).certify(by="ayse", at=WHEN)

    report = await setup.publish(without)

    assert report.removed == ("Top Product (up to 10)",)
    assert len(setup.server.charts) == 8
    assert not [c for c in setup.server.charts.values() if "Top Product" in c["slice_name"]]
    await setup.publish(without)  # no drift from the removal


async def test_a_chart_someone_added_is_never_removed(setup: Setup) -> None:
    await setup.publish()
    (board,) = setup.server.dashboards.values()
    setup.server.charts["theirs"] = {
        "id": 999, "slice_name": "Mine", "viz_type": "table", "params": {},
        "dataset_uuid": next(iter(setup.server.datasets)),
    }  # fmt: skip
    board["charts"].add("theirs")

    report = await setup.publish(force=True)

    assert report.removed == () and "theirs" in setup.server.charts


async def test_unpublish(setup: Setup) -> None:
    await setup.publish()
    assert await setup.publisher.unpublish(PATTERN, setup.profile, connection="main")
    assert not setup.server.dashboards and not setup.server.charts and not setup.server.datasets
    assert not await setup.publisher.unpublish(PATTERN, setup.profile, connection="main")


# -- reasons not to write at all -------------------------------------------------


async def test_a_draft_is_not_published_unasked(setup: Setup) -> None:
    with pytest.raises(PublishError, match="draft"):
        await setup.publish(setup.world.profile)
    assert setup.server.paths() == []

    report = await setup.publish(setup.world.profile, allow_draft=True)
    assert "published from a draft: it is not shown as certified" in report.warnings
    assert next(iter(setup.server.dashboards.values()))["certified_by"] == ""


async def test_a_profile_that_fails_its_checks_writes_nothing(setup: Setup) -> None:
    wrong = changed(setup.profile, roles__measure_1__expr="l.price_subtotal * s.currency_rate")
    wrong = wrong.certify(by="ayse", at=WHEN)

    with pytest.raises(PublishError, match="header_matches_lines"):
        await setup.publish(wrong)
    assert setup.server.paths() == []

    # Accepted by name, it goes through: the person said they know.
    report = await setup.publish(wrong, accept=frozenset({"header_matches_lines"}))
    assert report.figures["total_1"] == 2002.5


async def test_an_unknown_or_unfit_connection_writes_nothing(setup: Setup) -> None:
    with pytest.raises(PublishError, match=r"no connection named 'nope' \(it has: main, other\)"):
        await setup.publish(connection="nope")
    with pytest.raises(
        PublishError, match="mysql connection and the profile was written for postgres"
    ):
        await setup.publish(connection="other")
    assert setup.server.imports == 0


async def test_an_account_that_may_not_read_leaves_nothing_behind(setup: Setup) -> None:
    setup.server.deny = "permission denied for table sale_order"

    with pytest.raises(AccessError) as refused:
        await setup.publish()

    assert "permission denied" in str(refused.value)
    assert "Nothing was changed in the BI tool." in str(refused.value)
    assert refused.value.statements == grants(setup.profile, "bi_ro")
    assert len(refused.value.statements) == 6
    assert not setup.server.dashboards and not setup.server.charts and not setup.server.datasets


async def test_a_failed_update_leaves_the_dashboard_people_use_as_it_was(setup: Setup) -> None:
    await setup.publish()
    before = {u: dict(c) for u, c in setup.server.charts.items()}
    (board,) = setup.server.dashboards.values()
    setup.server.deny = "permission denied for table res_currency"
    newer = changed(setup.profile, roles__dimension_3=None).certify(by="ayse", at=WHEN)

    with pytest.raises(AccessError, match="Nothing was changed in the BI tool"):
        await setup.publish(newer)

    # The trial was written, asked and taken away; the real one was never touched.
    assert list(setup.server.dashboards.values()) == [board]
    assert {u: dict(c) for u, c in setup.server.charts.items()} == before
    assert len(setup.server.datasets) == 1


async def test_every_publication_is_tried_first_and_the_trial_is_taken_away(setup: Setup) -> None:
    await setup.publish()
    assert setup.server.imports == 2  # the trial, then the real one
    assert len(setup.server.dashboards) == 1 and len(setup.server.charts) == 9
    assert "(trial)" not in next(iter(setup.server.dashboards.values()))["dashboard_title"]


async def test_a_trial_left_behind_by_an_earlier_run_does_not_stand_in_the_way(
    setup: Setup,
) -> None:
    left = SupersetWriter().write(
        PATTERN, setup.profile, SqlglotDatasetCompiler().compile(setup.profile),
        database_uuid="db-8", variant="#trial",
    )  # fmt: skip
    await setup.host.publish(left)
    assert len(setup.server.dashboards) == 1

    await setup.publish()
    (board,) = setup.server.dashboards.values()
    assert board["uuid"] != left.dashboard_uuid and len(setup.server.charts) == 9


async def test_figures_of_another_database_are_not_accepted(setup: Setup) -> None:
    # Superset's connection points at a database that is not the one checked.
    other = Setup("odoo")
    other.source._run("DELETE FROM sale_order_line WHERE id = 1")
    setup.server.database = other.source

    with pytest.raises(
        PublishError, match="total_1: the BI tool says 5000.0, the source says 6000"
    ):
        await setup.publish()
    assert not setup.server.dashboards


async def test_without_a_source_nothing_is_compared(setup: Setup) -> None:
    report = await setup.publish(source=None)
    assert not report.compared and report.figures["total_1"] == 6000.0


# -- a plan writes nothing ---------------------------------------------------------


async def test_a_plan_says_what_would_happen(setup: Setup) -> None:
    plan = await setup.publisher.plan(
        PATTERN, setup.profile, connection="main", source=setup.source
    )
    assert plan.creates and plan.differences == () and plan.removes == ()
    assert plan.account == "bi_ro" and len(plan.grants) == 6
    assert plan.checks is not None and plan.checks.stops == ()
    assert setup.server.imports == 0

    await setup.publish()
    setup.server.chart_titled("Number of Rows")["slice_name"] = "Line count"
    without = changed(setup.profile, roles__dimension_3=None).certify(by="ayse", at=WHEN)
    plan = await setup.publisher.plan(PATTERN, without, connection="main")
    assert not plan.creates
    assert plan.differences == ("chart 'Line count' was changed",)
    assert plan.removes == ("Top Product (up to 10)",)
    assert setup.server.imports == 2  # the one publication: its trial and itself


# -- mysql ---------------------------------------------------------------------------


async def test_the_erpnext_world_publishes_through_a_mysql_connection() -> None:
    setup = Setup("erpnext", backend="mysql")
    report = await setup.publish()

    assert report.figures["total_1"] == 5750.0 and report.figures["rows"] == 4
    assert report.grants == (
        "GRANT SELECT ON `tabSales Order Item` TO 'bi_ro'@'%';",
        "GRANT SELECT ON `tabSales Order` TO 'bi_ro'@'%';",
    )


# -- the small parts -------------------------------------------------------------------


def test_grants_quote_what_they_name() -> None:
    profile = load_world("odoo").profile
    assert tables_read(profile) == (
        "sale_order_line", "sale_order", "product_product", "product_template",
        "product_category", "crm_team",
    )  # fmt: skip
    odd = changed(profile, fact__table='we"ird')
    assert grants(odd, 'o"x')[0] == 'GRANT SELECT ON "we""ird" TO "o""x";'
    tsql = changed(profile, dialect="tsql", fact__table="a]b")
    assert grants(tsql, "bi")[0] == "GRANT SELECT ON [a]]b] TO [bi];"
    mysql = load_world("erpnext").profile
    assert grants(mysql, "o'x")[0] == "GRANT SELECT ON `tabSales Order Item` TO 'o''x'@'%';"


def test_seal_and_drift() -> None:
    seal = seal_of({"dashboard": {"b": 1, "a": "ç"}, "chart/1": [1, 2]})
    assert seal == seal_of({"chart/1": [1, 2], "dashboard": {"a": "ç", "b": 1}})
    assert all(len(value) == 16 for value in seal.values())
    assert drift(seal, seal, {}) == ()
    assert drift(None, seal, {}) == (
        "it carries no seal: it was not published from here, or the seal was removed",
    )
    assert drift(seal, {**seal, "chart/1": "x"}, {"chart/1": "Rows"}) == (
        "chart 'Rows' was changed",
    )


async def test_grants_name_a_placeholder_when_the_account_is_not_known(setup: Setup) -> None:
    import httpx

    setup.server.answers[("GET", "/api/v1/database/8/connection")] = httpx.Response(
        403, json={"message": "Forbidden"}
    )
    report = await setup.publish()
    assert report.grants[0] == (
        'GRANT SELECT ON "sale_order_line" TO "<the BI tool\'s database account>";'
    )
