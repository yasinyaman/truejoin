"""The files Superset is sent: what is in them, and what never is."""

from __future__ import annotations

import io
import zipfile
from datetime import UTC, datetime

import pytest
import yaml

from tests.dashboards.support import load_world
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.superset.bundle import BACKENDS, build_publication, zipped
from truejoin.domain.dashboards.identity import Identity, output_column
from truejoin.domain.dashboards.profile import Profile, ProfileError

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
    assert turkish.files["charts/kpi_documents.yaml"]["slice_name"] == "Sipariş"
    assert turkish.files["charts/kpi_rows.yaml"]["slice_name"] == "Satır"
    assert turkish.title == "İşlemler · sale_order_line"
    assert publication(title="Satış").title == "Satış"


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
    assert profile.definition[:12] in dashboard["certification_details"]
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
