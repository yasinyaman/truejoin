"""Superset over its REST API: sign in, import, read back, ask.

Three things Superset 6.1 does that this client is written around:

* without a CSRF token and a ``Referer`` the import answers 200 with the
  sign-in page and writes nothing, so an answer counts only when it is JSON;
* an import says "OK" for whatever it took, so the dashboard is read back;
* with ``sparse`` the import resolves a dataset's database among the
  connections Superset already has, so no database file and no database
  password are sent.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import httpx

from truejoin.adapters.outbound.superset.bundle import zipped
from truejoin.ports.dashboard_host import (
    DashboardHostError,
    HostDatabase,
    Publication,
    Published,
)

DEFAULT_TIMEOUT_SECONDS = 60.0


class SupersetHost:
    """Implements :class:`truejoin.ports.dashboard_host.DashboardHost`."""

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        *,
        provider: str = "db",
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._credentials = {"username": username, "password": password, "provider": provider}
        self._http = httpx.AsyncClient(
            base_url=self._base, timeout=timeout_seconds, transport=transport
        )
        self._signed_in = False

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> SupersetHost:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    # -- the port ---------------------------------------------------------

    async def databases(self) -> list[HostDatabase]:
        query = "(columns:!(id,database_name,uuid,backend),page_size:1000)"
        body = await self._call("GET", "/api/v1/database/", params={"q": query})
        return [
            HostDatabase(int(d["id"]), d["database_name"], str(d["uuid"]), d.get("backend") or "")
            for d in body["result"]
        ]

    async def publish(self, publication: Publication) -> Published:
        await self._call(
            "POST",
            "/api/v1/assets/import/",
            files={
                "bundle": ("bundle.zip", zipped(publication, datetime.now(UTC)), "application/zip")
            },
            data={"sparse": "true"},
        )
        return await self._read_back(publication)

    async def figures(
        self, published: Published, metrics: tuple[str, ...], columns: tuple[str, ...] = ()
    ) -> list[dict[str, Any]]:
        body = await self._call(
            "POST",
            "/api/v1/chart/data",
            json={
                "datasource": {"id": published.dataset_id, "type": "table"},
                "result_format": "json",
                "result_type": "full",
                "queries": [{"metrics": list(metrics), "columns": list(columns)}],
            },
        )
        result = body["result"][0]
        if result.get("error"):
            raise DashboardHostError(f"Superset could not run the query: {result['error']}")
        return list(result["data"])

    # -- inside -----------------------------------------------------------

    async def _read_back(self, publication: Publication) -> Published:
        slug = publication.slug
        dashboard = (await self._call("GET", f"/api/v1/dashboard/{slug}"))["result"]
        if str(dashboard["uuid"]) != publication.dashboard_uuid:
            raise DashboardHostError(f"'{slug}' in Superset is another dashboard than the one sent")
        datasets = (await self._call("GET", f"/api/v1/dashboard/{slug}/datasets"))["result"]
        ours = [d for d in datasets if d.get("table_name") == publication.dataset_name]
        if len(ours) != 1:
            raise DashboardHostError(f"'{slug}' does not read the dataset that was sent")
        charts = (await self._call("GET", f"/api/v1/dashboard/{slug}/charts"))["result"]
        uuids = set()
        for chart in charts:
            detail = await self._call("GET", f"/api/v1/chart/{chart['id']}")
            uuids.add(str(detail["result"]["uuid"]))
        sent = {
            str(content["uuid"])
            for name, content in publication.files.items()
            if name.startswith("charts/")
        }
        if not sent <= uuids:
            raise DashboardHostError(
                f"'{slug}' holds {len(sent & uuids)} of the {len(sent)} charts that were sent"
            )
        return Published(
            dashboard_id=int(dashboard["id"]),
            dataset_id=int(ours[0]["id"]),
            url=f"{self._base}/superset/dashboard/{slug}/",
            chart_uuids=frozenset(uuids),
            dataset_sql=ours[0].get("sql") or "",
            database_id=int(ours[0]["database"]["id"]),
        )

    async def _sign_in(self) -> None:
        body = await self._send(
            "POST", "/api/v1/security/login", json={**self._credentials, "refresh": True}
        )
        self._http.headers["Authorization"] = f"Bearer {body['access_token']}"
        token = (await self._send("GET", "/api/v1/security/csrf_token/"))["result"]
        self._http.headers.update({"X-CSRFToken": token, "Referer": self._base})
        self._signed_in = True

    async def _call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        if not self._signed_in:
            await self._sign_in()
        return await self._send(method, path, **kwargs)

    async def _send(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        # Nothing of the request is put in an error: it may hold the password.
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.HTTPError as error:
            raise DashboardHostError(
                f"Superset did not answer {method} {path}: {type(error).__name__}"
            ) from None
        kind = response.headers.get("content-type", "")
        if "json" not in kind:
            raise DashboardHostError(
                f"Superset answered {method} {path} with {response.status_code} and no JSON "
                "(a sign-in page, usually: the account or its CSRF token was not accepted)"
            )
        try:
            body = response.json()
        except json.JSONDecodeError:
            raise DashboardHostError(
                f"Superset answered {method} {path} with broken JSON"
            ) from None
        if response.status_code >= 400 or not isinstance(body, dict):
            message = body.get("message") if isinstance(body, dict) else None
            raise DashboardHostError(
                f"Superset refused {method} {path} ({response.status_code}): {message}"
            )
        return body
