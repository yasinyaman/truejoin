"""Rename a chart in Superset through its own API, as a person with a script would.

    python3 scripts/dashboard-demo/film/rename_chart.py "Old name" "New name"

The film's last part runs it in a terminal (terminal.py) after Superset's own
screens refused to overwrite a chart Truejoin manages: the API still takes the
change, and the next publish finds it. Superset's sample account (admin /
admin, public); SUPERSET_URL says where. Standard library only.
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import urllib.request

SUPERSET = os.environ.get("SUPERSET_URL", "http://127.0.0.1:8088")
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(method: str, path: str, body: dict | None = None, headers: dict | None = None) -> dict:
    request = urllib.request.Request(
        SUPERSET + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Referer": SUPERSET, **(headers or {})},
        method=method,
    )
    with opener.open(request, timeout=60) as response:
        print(f"  {method} {path} -> {response.status}")
        return json.loads(response.read() or b"{}")


def main(old: str, new: str) -> None:
    token = call(
        "POST",
        "/api/v1/security/login",
        {"username": "admin", "password": "admin", "provider": "db"},
    )["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    csrf = call("GET", "/api/v1/security/csrf_token/", headers=auth)["result"]
    charts = call("GET", "/api/v1/chart/?q=(page_size:100)", headers=auth)["result"]
    chart = next(c for c in charts if c["slice_name"] == old)
    print(f"chart {chart['id']}: {old!r}")
    call("PUT", f"/api/v1/chart/{chart['id']}", {"slice_name": new}, {**auth, "X-CSRFToken": csrf})
    now = call("GET", f"/api/v1/chart/{chart['id']}", headers=auth)["result"]["slice_name"]
    print(f"chart {chart['id']}: {now!r}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
