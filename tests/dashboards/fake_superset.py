"""A stand-in for Superset 6.1 that behaves as the real one was seen to.

It keeps what an import sends and gives it back the way Superset does:
renumbered, with the dataset's uuid in a filter turned into an id, a
``datasource`` added to a chart's params, and the charts of an earlier import
still attached to the dashboard. Chart queries are answered by a database
handed in (the test world on DuckDB), so figures are real ones.
"""

from __future__ import annotations

import asyncio
import io
import json
import re
import zipfile
from typing import Any

import httpx
import yaml

from truejoin.adapters.outbound.superset.client import SupersetHost

HTML = httpx.Response(
    200, text="<!doctype html><title>Sign in</title>", headers={"content-type": "text/html"}
)


def _json(body: Any, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=body)


class FakeSuperset:
    def __init__(self, database: Any = None, *, backend: str = "postgresql") -> None:
        self.database = database
        self.connections = [
            {"id": 8, "database_name": "main", "uuid": "db-8", "backend": backend, "user": "bi_ro"},
            {"id": 9, "database_name": "other", "uuid": "db-9", "backend": "mysql", "user": "x"},
        ]
        self.dashboards: dict[str, dict[str, Any]] = {}  # by uuid
        self.charts: dict[str, dict[str, Any]] = {}
        self.datasets: dict[str, dict[str, Any]] = {}
        self.requests: list[httpx.Request] = []
        self.imports = 0
        self.deny: str | None = None  # an error every chart query answers with
        self.answers: dict[tuple[str, str], httpx.Response] = {}
        self._next = 100

    # -- for the tests ------------------------------------------------------

    def host(self, password: str = "pw") -> SupersetHost:
        return SupersetHost(
            "http://superset.test/", "admin", password, transport=httpx.MockTransport(self)
        )

    def paths(self) -> list[str]:
        return [r.url.path for r in self.requests]

    def chart_titled(self, title: str) -> dict[str, Any]:
        return next(c for c in self.charts.values() if c["slice_name"] == title)

    # -- the server ---------------------------------------------------------

    def _id(self) -> int:
        self._next += 1
        return self._next

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        method, path = request.method, request.url.path
        if (method, path) in self.answers:
            return self.answers[(method, path)]
        if path == "/api/v1/security/login":
            return _json({"access_token": "tok"})
        if path == "/api/v1/security/csrf_token/":
            return _json({"result": "csrf"})
        if request.headers.get("authorization") != "Bearer tok":
            return _json({"message": "Not authorized"}, 401)
        if method != "GET" and (
            request.headers.get("x-csrftoken") != "csrf" or "referer" not in request.headers
        ):
            return HTML
        if path == "/api/v1/database/":
            keys = ("id", "database_name", "uuid", "backend")
            return _json({"result": [{k: c[k] for k in keys} for c in self.connections]})
        if found := re.fullmatch(r"/api/v1/database/(\d+)/connection", path):
            user = next(c["user"] for c in self.connections if c["id"] == int(found[1]))
            uri = f"postgresql+psycopg2://{user}:XXXXXXXXXX@db.internal:5432/erp"
            return _json({"result": {"sqlalchemy_uri": uri, "parameters": {}}})
        if path == "/api/v1/assets/import/":
            return self._import(request)
        if path == "/api/v1/dashboard/":
            query = request.url.params["q"]
            prefix = re.search(r"value:'([^']+)'", query)[1]  # type: ignore[index]
            page = int(re.search(r"page:(\d+)", query)[1])  # type: ignore[index]
            listed = [b for b in self.dashboards.values() if b["slug"].startswith(prefix)]
            keys = ("uuid", "slug", "dashboard_title")
            shown = listed[page * 100 : (page + 1) * 100]
            return _json({"result": [{k: b[k] for k in keys} for b in shown]})
        if found := re.fullmatch(r"/api/v1/dashboard/([^/]+)", path):
            return self._dashboard(method, found[1])
        if found := re.fullmatch(r"/api/v1/dashboard/([^/]+)/datasets", path):
            board = self._by_slug(found[1])
            if board is None:
                return _json({"message": "Not found"}, 404)
            used = {self.charts[u]["dataset_uuid"] for u in board["charts"] if u in self.charts}
            return _json(
                {
                    "result": [
                        {"id": d["id"], "table_name": d["table_name"], "sql": d["sql"]}
                        for u, d in self.datasets.items()
                        if u in used
                    ]
                }
            )
        if path == "/api/v1/chart/" and method == "GET":
            board_id = int(re.search(r"value:(\d+)", request.url.params["q"])[1])  # type: ignore[index]
            board = next(b for b in self.dashboards.values() if b["id"] == board_id)
            return _json(
                {
                    "result": [
                        {
                            "id": c["id"],
                            "uuid": u,
                            "slice_name": c["slice_name"],
                            "viz_type": c["viz_type"],
                            "params": json.dumps(c["params"]),
                            "is_managed_externally": c.get("is_managed_externally", False),
                        }
                        for u, c in self.charts.items()
                        if u in board["charts"]
                    ]
                }
            )
        if path == "/api/v1/chart/data":
            return await self._data(json.loads(request.content))
        if found := re.fullmatch(r"/api/v1/(chart|dataset)/(\d+)", path):
            return self._one(method, found[1], int(found[2]))
        return _json({"message": "Not found"}, 404)

    def _by_slug(self, slug: str) -> dict[str, Any] | None:
        return next((b for b in self.dashboards.values() if b["slug"] == slug), None)

    def _dashboard(self, method: str, key: str) -> httpx.Response:
        board = self._by_slug(key) or next(
            (b for b in self.dashboards.values() if str(b["id"]) == key), None
        )
        if board is None:
            return _json({"message": "Not found"}, 404)
        if method == "DELETE":
            del self.dashboards[board["uuid"]]
            return _json({"message": "OK"})
        return _json(
            {
                "result": {
                    "id": board["id"],
                    "uuid": board["uuid"],
                    "dashboard_title": board["dashboard_title"],
                    "position_json": json.dumps(board["position"]),
                    "json_metadata": json.dumps(board["metadata"]),
                }
            }
        )

    def _one(self, method: str, kind: str, number: int) -> httpx.Response:
        store = self.charts if kind == "chart" else self.datasets
        uuid = next((u for u, o in store.items() if o["id"] == number), None)
        if uuid is None:
            return _json({"message": "Not found"}, 404)
        if method == "DELETE":
            del store[uuid]
            for board in self.dashboards.values():
                board["charts"].discard(uuid)
            return _json({"message": "OK"})
        found = store[uuid]
        if kind == "chart":
            return _json({"result": {"uuid": uuid, "slice_name": found["slice_name"]}})
        return _json(
            {
                "result": {
                    "id": found["id"],
                    "uuid": uuid,
                    "table_name": found["table_name"],
                    "sql": found["sql"],
                    "main_dttm_col": found["main_dttm_col"],
                    "columns": found["columns"],
                    "metrics": found["metrics"],
                    "extra": json.dumps(found["extra"]) if found["extra"] is not None else None,
                    "database": {"id": found["database_id"]},
                }
            }
        )

    def _import(self, request: httpx.Request) -> httpx.Response:
        body = request.content
        if b'name="sparse"' not in body:
            return httpx.Response(
                500, text="<html>error</html>", headers={"content-type": "text/html"}
            )
        start = body.index(b"PK\x03\x04")
        end = body.rindex(b"PK\x05\x06") + 22
        files = {}
        with zipfile.ZipFile(io.BytesIO(body[start:end])) as archive:
            for name in archive.namelist():
                files[name.removeprefix("bundle/")] = yaml.safe_load(archive.read(name))
        self.imports += 1
        for name, content in files.items():
            if name.startswith("datasets/"):
                connection = next(
                    (c for c in self.connections if c["uuid"] == content["database_uuid"]), None
                )
                if connection is None:
                    return httpx.Response(500, text="<html>", headers={"content-type": "text/html"})
                old = self.datasets.get(content["uuid"], {})
                self.datasets[content["uuid"]] = {
                    **content, "id": old.get("id") or self._id(), "database_id": connection["id"],
                }  # fmt: skip
        for name, content in files.items():
            if name.startswith("charts/"):
                old = self.charts.get(content["uuid"], {})
                dataset = self.datasets[content["dataset_uuid"]]
                params = {**content["params"], "datasource": f"{dataset['id']}__table"}
                self.charts[content["uuid"]] = {
                    **content, "id": old.get("id") or self._id(), "params": params,
                }  # fmt: skip
        for name, content in files.items():
            if name.startswith("dashboards/"):
                old = self.dashboards.get(content["uuid"], {})
                position = json.loads(json.dumps(content["position"]))
                placed = set()
                for node in position.values():
                    if isinstance(node, dict) and node.get("type") == "CHART":
                        node["meta"]["chartId"] = self.charts[node["meta"]["uuid"]]["id"]
                        placed.add(node["meta"]["uuid"])
                metadata = json.loads(json.dumps(content["metadata"]))
                for native in metadata.get("native_filter_configuration", []):
                    for target in native["targets"]:
                        if "datasetUuid" in target:
                            target["datasetId"] = self.datasets[target.pop("datasetUuid")]["id"]
                self.dashboards[content["uuid"]] = {
                    **content,
                    "id": old.get("id") or self._id(),
                    "position": position,
                    "metadata": metadata,
                    # As the real one: charts of an earlier import stay attached.
                    "charts": set(old.get("charts", set())) | placed,
                }
        return _json({"message": "OK"})

    async def _data(self, asked: dict[str, Any]) -> httpx.Response:
        if self.deny:
            return _json({"message": f"Error: {self.deny}"}, 400)
        dataset = next(
            (d for d in self.datasets.values() if d["id"] == asked["datasource"]["id"]), None
        )
        if dataset is None:
            return _json({"message": "Not found"}, 404)
        query = asked["queries"][0]
        expressions = {m["metric_name"]: m["expression"] for m in dataset["metrics"]}
        backend = next(c["backend"] for c in self.connections if c["id"] == dataset["database_id"])
        mark = "`" if backend == "mysql" else '"'
        columns = [f"{mark}{c}{mark}" for c in query["columns"]]
        parts = columns + [f"{expressions[m]} AS {mark}{m}{mark}" for m in query["metrics"]]
        sql = f"SELECT {', '.join(parts)} FROM ({dataset['sql']}) q"
        if columns:
            sql += " GROUP BY " + ", ".join(columns)
        rows = await self.database.execute_query(sql)
        await asyncio.sleep(0)
        return _json({"result": [{"data": json.loads(json.dumps(rows, default=float))}]})
