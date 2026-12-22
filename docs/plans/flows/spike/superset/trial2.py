"""More of the trial: a masked column, a user Truejoin does not know, and two saved charts."""
import json, urllib.request, urllib.error
BASE = "http://127.0.0.1:8088"
def call(method, path, token=None, body=None):
    request = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()[:600]
def login(user):
    return call("POST", "/api/v1/security/login", body={"username": user, "password": f"pw-{user}-trial", "provider": "db", "refresh": False})[1]["access_token"]
out = {}
admin = login("admin")
status, body = call("POST", "/api/v1/dataset/", admin, {"database": 1, "schema": None, "table_name": "musteriler_trial", "sql": "SELECT musteri_id, ad, tc_kimlik, kiraci, sube_kodu FROM musteriler"})
out["dataset_musteriler"] = status
status, found = call("GET", "/api/v1/dataset/?q=" + urllib.request.quote(json.dumps({"filters": [{"col": "table_name", "opr": "eq", "value": "musteriler_trial"}]})), admin)
customers = found["result"][0]["id"]
raw = {"datasource": {"id": customers, "type": "table"}, "force": True, "result_format": "json", "result_type": "full",
       "queries": [{"columns": ["ad", "tc_kimlik", "kiraci"], "metrics": [], "orderby": [["ad", True]], "row_limit": 100}]}
for user in ("ayse", "burak", "admin"):
    status, body = call("POST", "/api/v1/chart/data", login(user), raw)
    out[f"customers_as_{user}"] = body["result"][0]["data"] if status == 200 else (status, body)
total = {"datasource": {"id": 1, "type": "table"}, "force": True, "result_format": "json", "result_type": "full",
         "queries": [{"columns": [], "metrics": [{"expressionType": "SQL", "sqlExpression": "SUM(tutar)", "label": "toplam"}], "row_limit": 10}]}
status, body = call("POST", "/api/v1/chart/data", login("cem"), total)
out["as_cem_who_has_no_key"] = (status, (body if isinstance(body, str) else json.dumps(body))[:300])
metric = {"expressionType": "SQL", "sqlExpression": "SUM(tutar)", "label": "Toplam tutar", "hasCustomLabel": True, "optionName": "metric_toplam"}
charts = {
  "Toplam tutar (deneme)": {"viz_type": "big_number_total", "datasource": "1__table", "metric": metric, "subheader": "islemler, Truejoin üzerinden", "y_axis_format": ",.2f"},
  "Duruma göre tutar (deneme)": {"viz_type": "table", "datasource": "1__table", "query_mode": "aggregate", "groupby": ["durum"], "metrics": [metric], "row_limit": 100, "order_desc": True},
}
ids = {}
for name, params in charts.items():
    status, body = call("POST", "/api/v1/chart/", admin, {"slice_name": name, "viz_type": params["viz_type"], "datasource_id": 1, "datasource_type": "table", "params": json.dumps(params)})
    ids[name] = body["id"] if status == 201 else (status, body)
out["charts"] = ids
print(json.dumps(out, ensure_ascii=False, indent=1))
