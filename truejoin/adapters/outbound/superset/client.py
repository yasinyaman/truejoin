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

import itertools
import json
from datetime import UTC, datetime
from typing import Any, Literal, overload
from urllib.parse import unquote, urlsplit

import httpx

from truejoin.adapters.outbound.superset.bundle import (
    BACKENDS,
    normal_chart,
    normal_dashboard,
    normal_dataset,
    zipped,
)
from truejoin.domain.dashboards.identity import SLUG_PREFIX
from truejoin.domain.dashboards.seal import seal_of
from truejoin.ports.dashboard_host import (
    DashboardHostError,
    HostChart,
    HostDashboard,
    HostDatabase,
    HostState,
    Publication,
)

DEFAULT_TIMEOUT_SECONDS = 60.0


class _NotFound(DashboardHostError):
    """A 404: for some calls that is an answer, not a failure."""


def _seal_in(extra: Any) -> dict[str, str] | None:
    """The seal a publication left in a dataset's ``extra``, if it is still one."""
    try:
        seal = json.loads(extra or "{}")["truejoin"]["seal"]
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(seal, dict) or not all(isinstance(v, str) for v in seal.values()):
        return None
    return {str(key): value for key, value in seal.items()}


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
        verify_tls: bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._credentials = {"username": username, "password": password, "provider": provider}
        self._http = httpx.AsyncClient(
            base_url=self._base, timeout=timeout_seconds, verify=verify_tls, transport=transport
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

    def speaks(self, database: HostDatabase, dialect: str) -> bool:
        return BACKENDS.get(dialect) == database.backend

    async def account(self, database: HostDatabase) -> str:
        # Superset shows a connection's address only to who may edit connections,
        # which a publishing account need not be: then the name is not known.
        try:
            body = await self._call("GET", f"/api/v1/database/{database.id}/connection")
        except DashboardHostError:
            return ""
        result = body["result"]
        name = (result.get("parameters") or {}).get("username")
        if not name:
            # The address comes with its password masked; only the name is taken.
            name = urlsplit(result.get("sqlalchemy_uri") or "").username
        return unquote(name) if name else ""

    async def dashboards(self) -> list[HostDashboard]:
        found: list[HostDashboard] = []
        for page in itertools.count():
            # Superset gives a hundred at most, whatever is asked for.
            query = (
                f"(filters:!((col:slug,opr:sw,value:'{SLUG_PREFIX}')),"
                f"columns:!(uuid,slug,dashboard_title),order_column:dashboard_title,"
                f"order_direction:asc,page:{page},page_size:100)"
            )
            rows = (await self._call("GET", "/api/v1/dashboard/", params={"q": query}))["result"]
            found += [
                HostDashboard(str(d["uuid"]), d["dashboard_title"], self._address(d["slug"]))
                for d in rows
            ]
            if len(rows) < 100:
                break
        return found

    def _address(self, slug: str) -> str:
        return f"{self._base}/superset/dashboard/{slug}/"

    async def state(self, publication: Publication) -> HostState | None:
        slug = publication.slug
        found = await self._call("GET", f"/api/v1/dashboard/{slug}", missing_is_none=True)
        if found is None:
            return None
        dashboard = found["result"]
        if str(dashboard["uuid"]) != publication.dashboard_uuid:
            raise DashboardHostError(f"'{slug}' in Superset is another dashboard than this one")

        query = (
            f"(filters:!((col:dashboards,opr:rel_m_m,value:{int(dashboard['id'])})),"
            "columns:!(id,uuid,slice_name,params,viz_type,is_managed_externally),page_size:1000)"
        )
        rows = (await self._call("GET", "/api/v1/chart/", params={"q": query}))["result"]
        objects: dict[str, Any] = {}
        titles: dict[str, str] = {}
        charts = []
        for row in rows:
            key = f"chart/{row['uuid']}"
            params = json.loads(row.get("params") or "{}")
            objects[key] = normal_chart(row["slice_name"], row["viz_type"], params)
            titles[key] = row["slice_name"]
            charts.append(
                HostChart(
                    int(row["id"]), str(row["uuid"]), row["slice_name"],
                    bool(row.get("is_managed_externally")),
                )
            )  # fmt: skip

        objects["dashboard"] = normal_dashboard(
            dashboard["dashboard_title"],
            json.loads(dashboard.get("position_json") or "{}"),
            json.loads(dashboard.get("json_metadata") or "{}"),
        )
        titles["dashboard"] = dashboard["dashboard_title"]

        listed = (await self._call("GET", f"/api/v1/dashboard/{slug}/datasets"))["result"]
        ours = [d for d in listed if d.get("table_name") == publication.dataset_name]
        sealed = None
        dataset_id = database_id = 0
        if ours:
            dataset_id = int(ours[0]["id"])
            dataset = (await self._call("GET", f"/api/v1/dataset/{dataset_id}"))["result"]
            database_id = int(dataset["database"]["id"])
            objects["dataset"] = normal_dataset(
                dataset.get("sql") or "",
                dataset.get("main_dttm_col"),
                dataset.get("columns") or [],
                dataset.get("metrics") or [],
            )
            titles["dataset"] = dataset["table_name"]
            sealed = _seal_in(dataset.get("extra"))

        return HostState(
            dashboard_id=int(dashboard["id"]),
            dataset_id=dataset_id,
            database_id=database_id,
            url=self._address(slug),
            charts=tuple(charts),
            sealed=sealed,
            held=seal_of(objects),
            titles=titles,
        )

    async def publish(self, publication: Publication) -> HostState:
        archive = zipped(publication, datetime.now(UTC))
        await self._call(
            "POST",
            "/api/v1/assets/import/",
            files={"bundle": ("bundle.zip", archive, "application/zip")},
            data={"sparse": "true"},
        )
        state = await self.state(publication)
        if state is None:
            raise DashboardHostError(
                f"Superset said OK and holds no '{publication.slug}': nothing was written"
            )
        # Charts of an earlier publication stay attached until removed: only
        # what was sent is compared.
        missing = [k for k, v in publication.seal.items() if state.held.get(k) != v]
        if missing:
            raise DashboardHostError(
                f"'{publication.slug}' in Superset is not what was sent: "
                + ", ".join(sorted(missing))
            )
        return state

    async def figures(
        self, state: HostState, metrics: tuple[str, ...], columns: tuple[str, ...] = ()
    ) -> list[dict[str, Any]]:
        body = await self._call(
            "POST",
            "/api/v1/chart/data",
            json={
                "datasource": {"id": state.dataset_id, "type": "table"},
                "result_format": "json",
                "result_type": "full",
                "queries": [{"metrics": list(metrics), "columns": list(columns)}],
            },
        )
        result = body["result"][0]
        if result.get("error"):
            raise DashboardHostError(f"Superset could not run the query: {result['error']}")
        return list(result["data"])

    async def remove_charts(self, charts: tuple[HostChart, ...]) -> None:
        for chart in charts:
            await self._call("DELETE", f"/api/v1/chart/{chart.id}", missing_is_none=True)

    async def unpublish(self, state: HostState) -> None:
        await self._call("DELETE", f"/api/v1/dashboard/{state.dashboard_id}", missing_is_none=True)
        await self.remove_charts(tuple(c for c in state.charts if c.managed))
        if state.dataset_id:
            await self._call("DELETE", f"/api/v1/dataset/{state.dataset_id}", missing_is_none=True)

    # -- inside -----------------------------------------------------------

    async def _sign_in(self) -> None:
        body = await self._send(
            "POST", "/api/v1/security/login", json={**self._credentials, "refresh": True}
        )
        self._http.headers["Authorization"] = f"Bearer {body['access_token']}"
        token = (await self._send("GET", "/api/v1/security/csrf_token/"))["result"]
        self._http.headers.update({"X-CSRFToken": token, "Referer": self._base})
        self._signed_in = True

    @overload
    async def _call(
        self, method: str, path: str, *, missing_is_none: Literal[True], **kwargs: Any
    ) -> dict[str, Any] | None: ...

    @overload
    async def _call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]: ...

    async def _call(
        self, method: str, path: str, *, missing_is_none: bool = False, **kwargs: Any
    ) -> dict[str, Any] | None:
        if not self._signed_in:
            await self._sign_in()
        try:
            return await self._send(method, path, **kwargs)
        except _NotFound:
            if missing_is_none:
                return None
            raise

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
            if response.status_code >= 500:
                # Superset's import answers 500 with a page for reasons it only logs.
                raise DashboardHostError(
                    f"Superset failed on {method} {path} ({response.status_code}) and its log "
                    "has the reason. Seen when the account is asked to write over a dataset, "
                    "chart or dashboard it does not own: publish with the account that "
                    "published it first, or make that account an owner."
                )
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
            if response.status_code == 404:
                raise _NotFound(f"Superset has no {path} (404)")
            raise DashboardHostError(
                f"Superset refused {method} {path} ({response.status_code}): {message}"
            )
        return body
