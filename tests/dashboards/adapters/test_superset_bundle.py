"""The files Superset is sent: what is in them, and what never is."""

from __future__ import annotations

import datetime as dt
import io
import zipfile
from datetime import UTC, datetime

import duckdb
import pytest
import sqlglot
import yaml

from tests.dashboards.support import load_world
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.superset.bundle import BACKENDS, _params, build_publication, zipped
from truejoin.domain.dashboards.identity import Identity, output_column
from truejoin.domain.dashboards.months import in_month
from truejoin.domain.dashboards.pattern import Chart
from truejoin.domain.dashboards.plan import Need, Plan, planned
from truejoin.domain.dashboards.profile import Profile, ProfileError
from truejoin.ports.dashboard_host import Publication

DB = "5640a2ad-9eea-51ff-83e4-4f49ec65a138"
OTHER_DB = "9f81ca59-a741-57be-849b-c6acc506b489"
PATTERN = builtin_patterns()["transactions"]


def publication(world: str = "odoo", profile: Profile | None = None, **options):
    profile = profile or load_world(world).profile
    dataset = SqlglotDatasetCompiler().compile(profile)
    return build_publication(PATTERN, profile, dataset, database_uuid=DB, **options)


def test_the_bundle_holds_no_database_and_no_secret() -> None:
    sent = publication()
    assert not [name for name in sent.files if name.startswith("databases/")]
    text = yaml.safe_dump(sent.files).lower()
    assert "password" not in text and "sqlalchemy_uri" not in text


def test_the_dataset_is_the_profiles_select_on_the_named_connection() -> None:
    world = load_world("odoo")
    sent = publication()
    (dataset,) = [c for n, c in sent.files.items() if n.startswith("datasets/")]

    assert dataset["sql"] == SqlglotDatasetCompiler().compile(world.profile).sql
    assert dataset["schema"] is None
    assert dataset["database_uuid"] == DB
    assert dataset["uuid"] == sent.dataset_uuid
    assert dataset["main_dttm_col"] == "date"
    assert [c["column_name"] for c in dataset["columns"]] == list(world.profile.roles)
    kinds = {c["column_name"]: (c["type"], c["is_dttm"]) for c in dataset["columns"]}
    assert kinds["date"] == ("DATE", True)
    assert kinds["measure_1"] == ("NUMERIC", False)


@pytest.mark.parametrize(("world", "mark"), [("odoo", '"'), ("erpnext", "`")])
def test_metrics_are_written_in_the_sources_own_quoting(world: str, mark: str) -> None:
    sent = publication(world)
    (dataset,) = [c for n, c in sent.files.items() if n.startswith("datasets/")]
    metrics = {m["metric_name"]: m for m in dataset["metrics"]}

    assert metrics["total_1"]["expression"] == f"SUM({mark}measure_1{mark})"
    assert metrics["documents"]["expression"] == f"COUNT(DISTINCT {mark}document_id{mark})"
    assert metrics["rows"]["expression"] == f"COUNT({mark}row_id{mark})"
    assert metrics["per_document"]["expression"] == (
        f"(SUM({mark}measure_1{mark})) * 1.0 / NULLIF(COUNT(DISTINCT {mark}document_id{mark}), 0)"
    )
    assert "total_3" not in metrics  # no measure_3 in this profile
    assert metrics["documents"]["d3format"] == ",d"


def test_titles_come_from_the_profile_in_the_language_asked() -> None:
    turkish = publication(lang="tr")
    english = publication(lang="en")

    assert turkish.files["charts/trend.yaml"]["slice_name"] == "Zaman içinde Ciro"
    assert english.files["charts/trend.yaml"]["slice_name"] == "Revenue over time"
    assert turkish.files["charts/kpi_documents.yaml"]["slice_name"] == "Sipariş sayısı"
    assert turkish.files["charts/kpi_rows.yaml"]["slice_name"] == "Satır sayısı"
    assert turkish.title == "İşlemler · sale_order_line"
    assert publication(title="Satış").title == "Satış"


def test_an_amount_says_its_currency_and_a_count_does_not() -> None:
    def money(**options) -> dict[str, dict[str, str]]:
        files = publication(**options).files
        (dataset,) = [c for n, c in files.items() if n.startswith("datasets/")]
        return {m["metric_name"]: m["currency"] for m in dataset["metrics"] if "currency" in m}

    lira = {"symbol": "TRY", "symbolPosition": "prefix"}
    assert money(units={"measure_1": "TRY"}) == {"total_1": lira, "per_document": lira}
    # Superset asks the browser for the sign: a word that is no ISO code breaks the chart.
    assert money(units={"measure_1": "TL"}) == {}
    assert money() == {}


def test_charts_the_profile_cannot_draw_are_left_out_and_said() -> None:
    sent = publication()
    assert sent.dropped == {"kpi_total_3": ("measure_3",), "top_dimension_4": ("dimension_4",)}
    assert "charts/kpi_total_3.yaml" not in sent.files
    assert [q.chart for q in sent.queries] == [
        "kpi_total_1", "kpi_documents", "kpi_per_document", "kpi_rows", "kpi_total_2",
        "trend", "by_dimension_1", "by_dimension_2", "top_dimension_3",
    ]  # fmt: skip
    by = {q.chart: q for q in sent.queries}
    assert by["by_dimension_1"].columns == ("dimension_1",)
    assert by["trend"].columns == ()
    assert by["top_dimension_3"].metrics == ("total_1", "rows")


def test_a_breakdown_reads_highest_first_and_says_where_it_is_cut() -> None:
    files = publication().files
    bar = next(c for c in files.values() if c.get("viz_type") == "echarts_timeseries_bar")
    # Superset draws horizontal bars from the bottom up: ascending is highest on top.
    assert bar["params"]["orientation"] == "horizontal"
    assert bar["params"]["x_axis_sort_asc"] is True
    assert bar["params"]["xAxisLabelInterval"] == "0"
    assert bar["slice_name"].endswith(f"(up to {bar['params']['row_limit']})")
    turkish = publication(lang="tr").files["charts/top_dimension_3.yaml"]["slice_name"]
    assert turkish.endswith("(en çok 10)")
    share = Chart(type="pie", metrics=("total_1",), by="dimension_1")
    assert _params(share, ",d")["label_template"] == "{name}\n{percent}"


def test_every_chart_on_the_page_is_a_chart_that_is_sent() -> None:
    sent = publication()
    (dashboard,) = [c for n, c in sent.files.items() if n.startswith("dashboards/")]
    position = dashboard["position"]
    placed = {v["meta"]["uuid"] for k, v in position.items() if k.startswith("CHART-")}
    charts = {c["uuid"] for n, c in sent.files.items() if n.startswith("charts/")}

    assert placed == charts and len(charts) == 9
    for key, node in position.items():
        if key.startswith(("ROW-", "CHART-")):
            assert all(parent in position for parent in node["parents"])
    for key, node in position.items():
        if key.startswith("ROW-"):
            assert sum(position[c]["meta"]["width"] for c in node["children"]) <= 12
    assert all(
        c["dataset_uuid"] == sent.dataset_uuid for n, c in sent.files.items() if "charts/" in n
    )


def test_filters_are_the_date_and_the_bound_dimensions() -> None:
    sent = publication(lang="tr")
    (dashboard,) = [c for n, c in sent.files.items() if n.startswith("dashboards/")]
    filters = dashboard["metadata"]["native_filter_configuration"]

    assert [f["name"] for f in filters] == ["Sipariş tarihi", "Kategori", "Satış ekibi", "Ürün"]
    assert filters[0]["filterType"] == "filter_time" and filters[0]["targets"] == [{}]
    assert filters[1]["targets"] == [
        {"column": {"name": "dimension_1"}, "datasetUuid": sent.dataset_uuid}
    ]
    assert len({f["id"] for f in filters}) == 4


def test_publishing_again_names_the_same_objects() -> None:
    first, second = publication(), publication(lang="tr")
    uuids = lambda sent: sorted(c["uuid"] for c in sent.files.values())  # noqa: E731

    assert uuids(first) == uuids(second)
    assert first.slug == second.slug == "tj-transactions-sale-order-line-468ba878"


def test_another_connection_or_table_is_another_dashboard() -> None:
    here = Identity(DB, "transactions", "sale_order_line")
    assert Identity(OTHER_DB, "transactions", "sale_order_line").dashboard != here.dashboard
    assert Identity(DB, "transactions", "sale_order").dataset != here.dataset
    assert Identity(DB, "transactions", "sale_order_line", "second").slug != here.slug
    assert here.chart("trend") != here.chart("kpi_rows")
    assert here.chart("trend") == Identity(DB, "transactions", "sale_order_line").chart("trend")


def test_a_table_name_with_spaces_makes_a_plain_slug() -> None:
    sent = publication("erpnext")
    assert sent.slug.startswith("tj-transactions-tabsales-order-item-")
    assert sent.dataset_name.startswith("tj_transactions_tabsales_order_item_")
    assert Identity(DB, "transactions", "§§§").slug.startswith("tj-transactions-table-")


def test_only_a_certified_profile_is_shown_as_certified() -> None:
    profile = load_world("odoo").profile
    draft = publication(profile=profile)
    (dashboard,) = [c for n, c in draft.files.items() if n.startswith("dashboards/")]
    assert dashboard["certified_by"] == ""

    certified = publication(
        profile=profile.certify(by="ayse", at=datetime(2026, 12, 19, tzinfo=UTC))
    )
    (dashboard,) = [c for n, c in certified.files.items() if n.startswith("dashboards/")]
    (dataset,) = [c for n, c in certified.files.items() if n.startswith("datasets/")]
    assert dashboard["certified_by"] == "Truejoin"
    assert profile.digest in dashboard["certification_details"]
    assert dataset["extra"]["certification"]["certified_by"] == "Truejoin"


def test_a_profile_made_for_another_pattern_is_refused() -> None:
    profile = load_world("odoo").profile.model_copy(update={"pattern": "transactions@9.9.9"})
    with pytest.raises(ProfileError, match="made for"):
        publication(profile=profile)


def test_the_zip_is_what_the_import_takes() -> None:
    sent = publication()
    raw = zipped(sent, datetime(2026, 12, 19, tzinfo=UTC))
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        meta = yaml.safe_load(archive.read("bundle/metadata.yaml"))
        again = yaml.safe_load(archive.read(f"bundle/dashboards/{sent.slug}.yaml"))

    assert meta == {"version": "1.0.0", "type": "assets", "timestamp": "2026-12-19T00:00:00+00:00"}
    assert sorted(names) == sorted(["bundle/metadata.yaml", *(f"bundle/{n}" for n in sent.files)])
    assert again == sent.files[f"dashboards/{sent.slug}.yaml"]


def test_backends_and_quoting() -> None:
    assert BACKENDS == {
        "postgres": "postgresql",
        "mysql": "mysql",
        "tsql": "mssql",
        "oracle": "oracle",
    }
    assert output_column("oracle", "date") == '"date"'


def _compared(against: str = "year") -> Publication:
    needs = (
        Need(kind="total", metrics=("total_1",)),
        Need(kind="change", metrics=("total_1",), against=against),
        Need(kind="change", metrics=("per_document",), against=against),
        Need(kind="change", metrics=("total_1",), by="dimension_1", against=against),
    )
    profile = load_world("odoo").profile.model_copy(update={"plan": Plan(needs=needs)})
    titles = {name: role.title for name, role in profile.roles.items()}
    pattern = planned(PATTERN, profile.plan, titles)
    dataset = SqlglotDatasetCompiler().compile(profile)
    return build_publication(pattern, profile, dataset, database_uuid=DB)


def test_a_comparison_is_of_whole_months_whatever_the_page_is_filtered_to() -> None:
    sent = _compared()
    card = sent.files["charts/change_total_1_year.yaml"]
    # Not Superset's own comparison card: it is drawn only where a feature flag is on.
    assert card["viz_type"] == "table" and card["params"]["groupby"] == []
    assert card["params"]["metrics"] == [
        "total_1_last_year", "total_1_before_year", "total_1_difference_year",
    ]  # fmt: skip
    assert "last month against the same month a year before" in card["slice_name"]
    table = sent.files["charts/change_total_1_dimension_1_year.yaml"]
    assert table["viz_type"] == "table"
    assert table["params"]["timeseries_limit_metric"]["sqlExpression"].startswith("COALESCE(ABS(")
    # A ratio is worked out within its month: the sum of one over the count of the other.
    ratio = sent.metric_sql["per_document_last_year"]
    assert ratio.count("CASE WHEN") == 2 and "NULLIF(COUNT(DISTINCT CASE" in ratio
    assert "COALESCE" not in sent.metric_sql["per_document_difference_year"]

    (page,) = [c for n, c in sent.files.items() if n.startswith("dashboards/")]
    ids = {
        node["meta"]["sliceName"]: node["meta"]["chartId"]
        for key, node in page["position"].items()
        if key.startswith("CHART-")
    }
    fixed = {number for title, number in ids.items() if "last month against" in title}
    by_kind = {f["filterType"]: f for f in page["metadata"]["native_filter_configuration"]}
    assert len(fixed) == 3 and set(by_kind["filter_time"]["scope"]["excluded"]) == fixed
    assert by_kind["filter_select"]["scope"]["excluded"] == []


@pytest.mark.parametrize("dialect", ["postgres", "mysql", "tsql", "oracle"])
@pytest.mark.parametrize("against", ["month", "year"])
def test_a_month_is_the_whole_calendar_month(dialect: str, against: str) -> None:
    """Every day of three years is asked, and the ones a month holds are the calendar's."""
    this = dt.date.today().replace(day=1)
    back = {"last": 1, "before": 2 if against == "month" else 13}
    with duckdb.connect() as db:
        for part, months in back.items():
            where = in_month(dialect, "d", part, against)
            assert ":" not in where and "%" not in where  # what a driver takes for a parameter
            asked = sqlglot.transpile(
                f"SELECT MIN(d) AS a, MAX(d) AS b, COUNT(*) AS n FROM days WHERE {where}",
                read=dialect, write="duckdb",
            )[0]  # fmt: skip
            db.execute(
                "CREATE OR REPLACE TABLE days AS SELECT CAST(d AS DATE) AS d FROM "
                "range(CURRENT_DATE - INTERVAL 3 YEAR, CURRENT_DATE + INTERVAL 1 DAY, "
                "INTERVAL 1 DAY) t(d)"
            )
            first, last, days = db.execute(asked).fetchone()
            whole = this.year * 12 + this.month - 1 - months
            start = dt.date(whole // 12, whole % 12 + 1, 1)
            after = dt.date((whole + 1) // 12, (whole + 1) % 12 + 1, 1)
            assert (first, last) == (start, after - dt.timedelta(days=1)), (part, asked)
            assert days == (after - start).days
