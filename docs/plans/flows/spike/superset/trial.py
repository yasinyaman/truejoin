"""The trial: two Superset users ask one dataset the same question; Truejoin answers each as themselves."""
import json, sys, urllib.request, urllib.error

BASE = "http://127.0.0.1:8088"

def call(method, path, token=None, body=None):
    request = urllib.request.Request(BASE + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()[:1500]

def login(user):
    status, body = call("POST", "/api/v1/security/login", body={"username": user, "password": f"pw-{user}-trial", "provider": "db", "refresh": False})
    assert status == 200, (status, body)
    return body["access_token"]

out = {}
admin = login("admin")
status, body = call("POST", "/api/v1/database/", admin, {"database_name": "Truejoin (smoke)", "sqlalchemy_uri": "truejoin://127.0.0.1:8765/smoke", "expose_in_sqllab": True})
out["create_database"] = status if status == 201 else (status, body)
if status != 201:
    status, found = call("GET", "/api/v1/database/?q=" + urllib.request.quote(json.dumps({"filters": [{"col": "database_name", "opr": "eq", "value": "Truejoin (smoke)"}]})), admin)
    database_id = found["result"][0]["id"]
else:
    database_id = body["id"]
status, body = call("POST", "/api/v1/dataset/", admin, {"database": database_id, "schema": None, "table_name": "islemler_trial", "sql": "SELECT islem_id, musteri_id, kiraci, tutar, durum FROM islemler"})
out["create_dataset"] = status if status == 201 else (status, body)
if status == 201:
    dataset_id = body["id"]
else:
    status, found = call("GET", "/api/v1/dataset/?q=" + urllib.request.quote(json.dumps({"filters": [{"col": "table_name", "opr": "eq", "value": "islemler_trial"}]})), admin)
    dataset_id = found["result"][0]["id"]
out["ids"] = {"database": database_id, "dataset": dataset_id}

query = {"datasource": {"id": dataset_id, "type": "table"}, "force": True, "result_format": "json", "result_type": "full",
         "queries": [{"columns": ["durum"], "metrics": [{"expressionType": "SQL", "sqlExpression": "SUM(tutar)", "label": "toplam"}, {"expressionType": "SQL", "sqlExpression": "COUNT(*)", "label": "adet"}], "orderby": [["durum", True]], "row_limit": 100}]}
for user in ("ayse", "burak", "admin"):
    status, body = call("POST", "/api/v1/chart/data", login(user), query)
    if status == 200:
        result = body["result"][0]
        out[user] = {"rows": result["data"], "sql": " ".join(result["query"].split())[:300]}
    else:
        out[user] = (status, body)
print(json.dumps(out, ensure_ascii=False, indent=1))
