"""Spike: one sales dashboard, two ERPs, through Superset 6.1's assets import.

Reference only, not product code. It shows the file layout Superset accepts, stable
uuids, the CSRF step and the three calls that matter. Needs `requests` and `pyyaml`.

  SUPERSET_URL SUPERSET_USER SUPERSET_PASSWORD   where to publish
  DB_URI        e.g. postgresql+psycopg2://bi_ro:XXXXXXXXXX@host:5432/odoo19 (keep the X's)
  DB_PASSWORD   the real password, sent beside the bundle, never inside it
  DATASET_SQL_FILE  optional: a file holding one SELECT. The dataset is then a virtual one
                    (Superset runs the SELECT itself) and no view is needed in the database.
  python superset_bundle.py <binding name, e.g. odoo19>
"""

import datetime
import io
import json
import os
import sys
import uuid
import zipfile

import requests
import yaml

NAME = sys.argv[1] if len(sys.argv) > 1 else "odoo19"
BASE = os.environ["SUPERSET_URL"].rstrip("/")
NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, f"truejoin/pack/satis/{NAME}")


def uid(kind: str) -> str:
    """The same object gets the same uuid on every run: that is what prevents copies."""
    return str(uuid.uuid5(NAMESPACE, kind))


COLUMNS = [
    ("tarih", "DATE", True, "Tarih"),
    ("urun", "TEXT", False, "Ürün"),
    ("kategori", "TEXT", False, "Kategori"),
    ("ekip", "TEXT", False, "Ekip"),
    ("sirket", "TEXT", False, "Şirket"),
    ("siparis_id", "TEXT", False, "Sipariş no"),
    ("miktar", "NUMERIC", False, "Miktar"),
    ("tutar", "NUMERIC", False, "Tutar"),
]
METRICS = [
    ("ciro", "SUM(tutar)", "Ciro"),
    ("siparis", "COUNT(DISTINCT siparis_id)", "Sipariş"),
    ("sepet", "SUM(tutar) / NULLIF(COUNT(DISTINCT siparis_id), 0)", "Sepet ortalaması"),
]
CHARTS = {
    "ciro": ("Ciro", "big_number_total", {"metric": "ciro", "y_axis_format": ",.0f"}),
    "siparis": ("Sipariş", "big_number_total", {"metric": "siparis"}),
    "sepet": ("Sepet ortalaması", "big_number_total", {"metric": "sepet", "y_axis_format": ",.0f"}),
    "trend": (
        "Haftalık ciro",
        "echarts_timeseries_line",
        {"x_axis": "tarih", "time_grain_sqla": "P1W", "metrics": ["ciro"], "groupby": []},
    ),
    "kategori": (
        "Kategoriye göre ciro",
        "echarts_timeseries_bar",
        {"x_axis": "kategori", "metrics": ["ciro"], "groupby": [], "orientation": "horizontal"},
    ),
    "urun": (
        "En çok satan ürünler",
        "table",
        {"query_mode": "aggregate", "groupby": ["urun"], "metrics": ["ciro", "siparis"],
         "row_limit": 10, "order_desc": True},
    ),
}
ROWS = [(["ciro", "siparis", "sepet"], 4, 22), (["trend"], 12, 45), (["kategori", "urun"], 6, 50)]


def layout() -> dict:
    """The grid is 12 wide; every child names its parents or the page drops it."""
    pos: dict = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
        "GRID_ID": {"id": "GRID_ID", "type": "GRID", "children": [], "parents": ["ROOT_ID"]},
        "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": f"Satış · {NAME}"}},
    }
    for i, (keys, width, height) in enumerate(ROWS):
        row = f"ROW-{i}"
        pos["GRID_ID"]["children"].append(row)
        pos[row] = {"id": row, "type": "ROW", "children": [], "parents": ["ROOT_ID", "GRID_ID"],
                    "meta": {"background": "BACKGROUND_TRANSPARENT"}}
        for key in keys:
            cid = f"CHART-{key}"
            pos[row]["children"].append(cid)
            pos[cid] = {"id": cid, "type": "CHART", "children": [],
                        "parents": ["ROOT_ID", "GRID_ID", row],
                        "meta": {"uuid": uid(f"chart/{key}"), "chartId": 1, "width": width,
                                 "height": height, "sliceName": CHARTS[key][0]}}
    return pos


def files() -> dict[str, dict]:
    db = f"{NAME}_tj"
    out: dict[str, dict] = {
        "metadata.yaml": {"version": "1.0.0", "type": "assets",
                          "timestamp": datetime.datetime.now(datetime.UTC).isoformat()},
        f"databases/{db}.yaml": {
            "database_name": db, "sqlalchemy_uri": os.environ["DB_URI"], "uuid": uid("database"),
            "version": "1.0.0", "expose_in_sqllab": False, "allow_dml": False, "allow_ctas": False,
            "allow_cvas": False, "allow_run_async": False, "allow_csv_upload": False, "extra": {}},
        f"datasets/{db}/satis.yaml": {
            "table_name": "satis", "schema": "tj", "uuid": uid("dataset"),
            "database_uuid": uid("database"), "version": "1.0.0", "main_dttm_col": "tarih",
            "extra": {"certification": {"certified_by": "truejoin", "details": "satis 0.1.0"}},
            "columns": [{"column_name": c, "type": t, "is_dttm": d, "verbose_name": v,
                         "groupby": True, "filterable": True, "is_active": True}
                        for c, t, d, v in COLUMNS],
            "metrics": [{"metric_name": n, "expression": e, "verbose_name": v}
                        for n, e, v in METRICS]},
        "dashboards/satis.yaml": {
            "dashboard_title": f"Satış · {NAME}", "slug": f"tj-satis-{NAME}",
            "uuid": uid("dashboard"), "version": "1.0.0", "position": layout(), "metadata": {},
            "published": True, "certified_by": "truejoin", "certification_details": "satis 0.1.0"},
    }
    if sql_file := os.environ.get("DATASET_SQL_FILE"):
        with open(sql_file, encoding="utf-8") as handle:
            out[f"datasets/{db}/satis.yaml"].update(
                sql=handle.read().strip().rstrip(";"), schema=None, table_name=f"tj_satis_{NAME}")
    for key, (title, viz, params) in CHARTS.items():
        out[f"charts/{key}.yaml"] = {
            "slice_name": title, "viz_type": viz, "uuid": uid(f"chart/{key}"), "version": "1.0.0",
            "dataset_uuid": uid("dataset"), "params": {"viz_type": viz, **params}}
    return out


def expect_json(response: requests.Response) -> dict:
    """Without a CSRF token Superset answers 200 with its sign-in page: the status proves nothing."""
    if not response.ok or "json" not in response.headers.get("content-type", ""):
        raise SystemExit(f"{response.request.method} {response.url}: {response.status_code}, not JSON")
    return response.json()


def main() -> None:
    http = requests.Session()
    token = expect_json(http.post(f"{BASE}/api/v1/security/login", json={
        "username": os.environ["SUPERSET_USER"], "password": os.environ["SUPERSET_PASSWORD"],
        "provider": "db", "refresh": True}))["access_token"]
    http.headers["Authorization"] = f"Bearer {token}"
    csrf = expect_json(http.get(f"{BASE}/api/v1/security/csrf_token/"))["result"]
    http.headers.update({"X-CSRFToken": csrf, "Referer": BASE})

    bundle = files()
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        for name, content in bundle.items():
            z.writestr(f"bundle/{name}", yaml.safe_dump(content, allow_unicode=True))
    secrets = {n: os.environ["DB_PASSWORD"] for n in bundle if n.startswith("databases/")}
    expect_json(http.post(f"{BASE}/api/v1/assets/import/",
                          files={"bundle": ("bundle.zip", raw.getvalue(), "application/zip")},
                          data={"passwords": json.dumps(secrets)}))

    slug = f"tj-satis-{NAME}"
    charts = expect_json(http.get(f"{BASE}/api/v1/dashboard/{slug}/charts"))["result"]
    names = [c["slice_name"] for c in charts]
    assert len(names) == len(CHARTS), names
    dataset = expect_json(http.get(f"{BASE}/api/v1/dashboard/{slug}/datasets"))["result"][0]["id"]
    data = expect_json(http.post(f"{BASE}/api/v1/chart/data", json={
        "datasource": {"id": dataset, "type": "table"}, "result_format": "json",
        "result_type": "full", "queries": [{"metrics": [m[0] for m in METRICS], "columns": []}]}))
    print(slug, len(names), "charts", data["result"][0]["data"][0])


if __name__ == "__main__":
    main()
