"""The cache part: with Superset's result cache on, does the second user get the first user's rows?"""
import json, sys, urllib.request, urllib.error
BASE = "http://127.0.0.1:8088"
def call(method, path, token=None, body=None):
    request = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()[:400]
def login(user):
    return call("POST", "/api/v1/security/login", body={"username": user, "password": f"pw-{user}-trial", "provider": "db", "refresh": False})[1]["access_token"]
impersonate = sys.argv[1] == "impersonate"
status, _ = call("PUT", "/api/v1/database/1", login("admin"), {"impersonate_user": impersonate})
query = {"datasource": {"id": 1, "type": "table"}, "force": False, "result_format": "json", "result_type": "full",
         "queries": [{"columns": [], "metrics": [{"expressionType": "SQL", "sqlExpression": "SUM(tutar)", "label": "toplam"}], "row_limit": 10}]}
out = {"impersonate_user_on_connection": impersonate, "set_status": status}
for user in ("ayse", "burak", "ayse"):
    status, body = call("POST", "/api/v1/chart/data", login(user), query)
    r = body["result"][0] if status == 200 else None
    out.setdefault("asked_in_order", []).append({"user": user, "toplam": r["data"][0]["toplam"] if r else (status, body), "from_cache": r.get("is_cached") if r else None})
print(json.dumps(out, ensure_ascii=False))
