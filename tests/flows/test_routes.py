"""``/flows``: who may read a flow's figures, what they are told, and what is recorded."""

from __future__ import annotations

import asyncio
import json
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.flows.support import Served, load_world
from truejoin.adapters.inbound.http.app import olap_maskings
from truejoin.adapters.inbound.http.auth import AuthManager
from truejoin.adapters.inbound.http.routes.flows import create_flows_router
from truejoin.application.settings import ApiKeyConfig, AuthConfig, DatabaseConfig, MaskingConfig

SUPPLY = load_world("tedarik")
JUNE = SUPPLY.expected["windows"]["june"]
RULES = {"purchase_order": [{"column": "state", "value": "done"}]}
#: On a table no flow here reads: the caller is one held to row rules all the same.
ELSEWHERE = {"somewhere_else": [{"column": "state", "value": "done"}]}
KEYS = [
    ApiKeyConfig(key="k-reader", name="reader", permissions=["read"], tenant="t", roles=["dpo"]),
    ApiKeyConfig(key="k-plain", name="plain", permissions=["read"]),
    ApiKeyConfig(key="k-ruled", name="ruled", permissions=["all"], row_filters=RULES),
    ApiKeyConfig(key="k-elsewhere", name="elsewhere", permissions=["all"], row_filters=ELSEWHERE),
    ApiKeyConfig(key="k-asker", name="asker", permissions=["query"]),
]
PATHS = (
    "/flows",
    "/flows/supply-chain",
    "/flows/supply-chain/metrics",
    "/flows/supply-chain/history",
)


class Site:
    def __init__(
        self,
        folder: Path,
        *worlds: str,
        env: str = "production",
        auth: AuthConfig | None = AuthConfig(enabled=True, api_keys=KEYS),  # noqa: B008
        **served: Any,
    ) -> None:
        self.served = Served(folder, *(worlds or ("tedarik",)), **served)
        app = FastAPI()
        app.include_router(
            create_flows_router(
                self.served.container,
                auth and AuthManager(auth),
                env,
                olap_maskings(self.served.container),
            )
        )
        self.client = TestClient(app, raise_server_exceptions=False)
        for world in worlds or ("tedarik",):
            for flow in load_world(world).flows.values():
                asyncio.run(self.served.flows.certify(flow, world, by="ayse"))

    def get(self, path: str, key: str | None = "k-reader", **params: str) -> Any:
        if path.endswith("/metrics"):
            params = {**JUNE, **params}
        if path.endswith("/history"):
            params = {"to": JUNE["to"], **params}
        headers = {} if key is None else {"X-API-Key": key}
        return self.client.get(path, headers=headers, params=params)


@pytest.fixture
def site(tmp_path: Path) -> Site:
    return Site(tmp_path, least=3)


# -- who -------------------------------------------------------------------------------


@pytest.mark.parametrize("path", PATHS)
def test_nobody_unknown_and_nobody_without_read_is_answered(site: Site, path: str) -> None:
    assert site.get(path, key=None).status_code == 401
    assert site.get(path, key="nope").status_code == 401
    assert site.get(path, key="k-asker").status_code == 403
    assert site.get(path).status_code == 200


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("key", ["k-ruled", "k-elsewhere"])
def test_a_caller_with_row_rules_is_refused(site: Site, path: str, key: str) -> None:
    refused = site.get(path, key=key)
    assert refused.status_code == 403 and "row rules" in refused.json()["detail"]
    # As /olap records what it refuses: who, what they asked for, and nothing of it.
    (event,) = site.served.events()
    assert (event["event"], event["action"], event["status"]) == ("data_access", "read", 403)
    assert (event["actor"], event["database"]) == (key.removeprefix("k-"), "tedarik")
    assert event.get("flow", "") == ("" if path == "/flows" else "supply-chain")
    assert event["row_count"] is None and event["table"] == ""


def test_what_a_refused_caller_typed_is_recorded_only_when_it_is_a_name(site: Site) -> None:
    site.get("/flows/a%0Aforged line", key="k-ruled", database="nope\nforged")
    site.get("/flows/" + "x" * 101, key="k-ruled", database="tedarik")
    site.get("/flows/not-kept/metrics", key="k-ruled")
    forged, long, unknown = site.served.events()
    assert (forged.get("flow", ""), forged["database"]) == ("", "")
    assert (long.get("flow", ""), long["database"]) == ("", "tedarik")
    assert unknown["flow"] == "not-kept"
    assert "forged" not in site.served.trail.read_text()


def test_a_caller_with_no_key_or_no_permission_is_recorded_as_elsewhere(site: Site) -> None:
    # The gateway's own way: a key that is none is a sign_in refused (by the authentication,
    # whatever the route); no key, and a key without the permission, leave no event.
    site.get("/flows", key=None)
    site.get("/flows", key="k-asker")
    assert site.served.events() == []


@pytest.mark.parametrize("path", PATHS)
def test_a_caller_with_masked_columns_is_refused_and_an_exempt_one_is_not(
    tmp_path: Path, path: str
) -> None:
    masking = MaskingConfig(enabled=True, rules={"email": "redact"}, exempt_roles=["dpo"])
    site = Site(tmp_path, masking=masking.model_dump())
    assert site.get(path, key="k-plain").status_code == 403
    assert site.get(path, key="k-reader").status_code == 200
    refused, given = site.served.events()
    assert (refused["actor"], refused["status"]) == ("plain", 403)
    assert (given["actor"], given["status"]) == ("reader", 200)


@pytest.mark.parametrize("path", PATHS)
def test_a_path_made_public_answers_nobody_in_particular(tmp_path: Path, path: str) -> None:
    auth = AuthConfig(enabled=True, api_keys=KEYS, public_paths=["/flows"])
    site = Site(tmp_path, auth=auth)
    assert site.get(path, key=None).status_code == 403


@pytest.mark.parametrize("path", PATHS)
def test_without_authentication_it_is_served_in_development_only(tmp_path: Path, path: str) -> None:
    for auth in (None, AuthConfig(enabled=False)):
        for env in ("production", "staging"):
            refused = Site(tmp_path, env=env, auth=auth).get(path, key=None)
            assert refused.status_code == 409
            assert "Authentication is off" in refused.json()["detail"]
        assert Site(tmp_path, env="development", auth=auth).get(path, key=None).status_code == 200


def test_the_routes_that_read_take_nothing_else(site: Site) -> None:
    for method in ("post", "put", "patch", "delete"):
        for path in PATHS:
            said = getattr(site.client, method)(path, headers={"X-API-Key": "k-reader"})
            assert said.status_code == 405, (method, path)


# -- what ------------------------------------------------------------------------------


def test_the_list_has_the_certified_flows_that_fit(site: Site) -> None:
    said = site.get("/flows").json()
    assert said["database"] == "tedarik"
    flows = {flow["name"]: flow for flow in said["flows"]}
    assert set(flows) == {"supply-chain", "work-orders"}
    assert flows["supply-chain"]["fit"] == "exact"
    assert flows["supply-chain"]["certified"]["by"] == "ayse"
    assert flows["supply-chain"]["digest"] == SUPPLY.flow.digest
    site.served.factory.since["mrp_workorder", "state"] = "INTEGER"
    assert [flow["name"] for flow in site.get("/flows").json()["flows"]] == ["supply-chain"]


def test_a_flow_is_told_with_its_definition_places_and_evidence(site: Site) -> None:
    said = site.get("/flows/supply-chain").json()
    assert (said["name"], said["fit"], said["dialect"]) == ("supply-chain", "exact", "postgres")
    assert said["tables"][0] == "purchase_order" and len(said["tables"]) == 4
    assert said["positions"]["requested"] == [0, 0]
    definition = said["definition"]
    assert definition["follows"] == "order"
    assert definition["stages"][2]["id"] == "received"
    assert definition["stages"][2]["evidence"] == {"source": "human"}
    assert definition["links"]["receipt_of_order"]["from"] == "receipt"
    assert "certification" not in definition and "layout" not in definition


def test_the_figures_of_a_window_with_small_groups_held_back(site: Site) -> None:
    said = site.get("/flows/supply-chain/metrics").json()
    hidden = {"value": None, "below": 3}
    assert (said["from"], said["to"], said["least"]) == (
        "2026-05-31T21:00:00", "2026-06-30T21:00:00", 3,
    )  # fmt: skip
    assert said["counted"] == {"value": 11}
    assert said["stock"]["requested"] == hidden and said["stock"]["delivered"] == {"value": 4}
    moves = {(move["from"], move["to"]): move for move in said["transitions"]}
    assert moves["received", "stored"]["objects"] == {"value": 4}
    assert moves["received", "stored"]["median_days"] == {"value": 6.0}
    assert moves["approved", "received"]["median_days"] == hidden
    assert said["measures"]["amount"]["amount"]["delivered"] == {"value": 3800.0}
    assert said["measures"]["amount"]["undated"] is None
    assert said["late"]["received"] == {
        "share": hidden, "judged": hidden, "undated": {"value": 0},
    }  # fmt: skip
    assert said["without"] == ""
    # Whole numbers are whole, and no number is beside a figure held back.
    assert isinstance(said["counted"]["value"], int)


def test_the_transitions_are_listed_alike_whatever_order_the_source_answers_in(
    site: Site,
) -> None:
    listed = []
    for backwards in (False, True):
        site.served.factory.hands_back = partial(sorted, key=str, reverse=backwards)
        listed.append(site.get("/flows/supply-chain/metrics").json()["transitions"])
    assert listed[0] == listed[1]


def test_a_flow_of_today_gives_what_it_has_and_says_why_no_more(site: Site) -> None:
    said = site.get("/flows/work-orders/metrics").json()
    assert said["stock"]["finished"] == {"value": 6} and "only today's state" in said["without"]
    assert said["inflow"] == {} and said["transitions"] == []


def test_the_display_rule_is_said_for_what_it_is(site: Site) -> None:
    about = site.client.get("/openapi.json").json()["paths"]["/flows/{name}/metrics"]["get"]
    words = " ".join(about["description"].split())
    assert "rule of display" in words and "not a protection" in words


# -- which database --------------------------------------------------------------------


def test_the_one_database_need_not_be_named(tmp_path: Path) -> None:
    one = Site(tmp_path / "one")
    assert one.get("/flows", database="tedarik").json() == one.get("/flows").json()
    assert one.get("/flows", database="nope").status_code == 404
    two = Site(tmp_path / "two", "tedarik", "musteri")
    for path in PATHS:
        unsaid = two.get(path)
        assert unsaid.status_code == 422 and "?database=" in unsaid.json()["detail"]
        assert two.get(path, database="tedarik").status_code == 200
    # Certified on the other database, which is written for another engine.
    assert two.get("/flows/supply-chain", database="musteri").status_code == 409


def test_a_database_added_later_is_asked_at_once(site: Site) -> None:
    later = DatabaseConfig(name="later", type="postgresql", database="tedarik", username="u")
    site.served.container.settings.databases.append(later)
    assert site.get("/flows/supply-chain", database="later").status_code == 200
    site.served.container.settings.databases.remove(later)
    assert site.get("/flows/supply-chain", database="later").status_code == 404


# -- refusals --------------------------------------------------------------------------


def test_each_refusal_has_its_status_and_no_sql(site: Site) -> None:
    metrics = "/flows/supply-chain/metrics"
    assert site.get("/flows/nope").status_code == 404
    assert site.get(metrics, **{"from": JUNE["to"], "to": JUNE["from"]}).status_code == 422
    assert site.get(metrics, to="2026-06-30T21:00:00+03:00").status_code == 422
    assert site.get(metrics, to="yesterday").status_code == 422
    assert site.client.get(metrics, headers={"X-API-Key": "k-reader"}).status_code == 422

    async def broken(statement: str) -> None:
        raise RuntimeError(f"{statement}: the row 4711 is broken")

    site.served.factory.before = broken
    down = site.get(metrics)
    assert down.status_code == 502 and "RuntimeError" in down.json()["detail"]
    assert "SELECT" not in down.text and "4711" not in down.text
    site.served.factory.before = None

    site.served.factory.since["purchase_order", "amount_total"] = None
    for path in PATHS[1:]:
        gone = site.get(path)
        assert gone.status_code == 409 and "is for" in gone.json()["detail"]
        assert "amount_total" not in gone.text
    site.served.factory.since["purchase_order", "amount_total"] = "VARCHAR"
    for path in PATHS[1:]:
        changed = site.get(path)
        assert changed.status_code == 409 and "certified again" in changed.json()["detail"]


@pytest.mark.parametrize("path", PATHS)
def test_a_source_that_stalls_is_one_that_did_not_answer(site: Site, path: str) -> None:
    object.__setattr__(site.served.flows, "query_seconds", 0.05)
    site.served.factory.stalled = {"get_tables"}
    down = site.get(path)
    assert down.status_code == 502
    assert down.json()["detail"] == "The database 'tedarik' did not answer (TimeoutError)"


def test_a_file_changed_by_hand_is_said_to_be_one(site: Site) -> None:
    for file in site.served.folder.glob("*purchase-order*.yaml"):
        file.write_text(file.read_text().replace("state <> 'cancel'", "state = 'done'"))
    refused = site.get("/flows/supply-chain/metrics")
    assert refused.status_code == 409 and "by hand" in refused.json()["detail"]


def test_a_busy_server_says_when_to_come_back(site: Site) -> None:
    flows = site.served.flows
    object.__setattr__(flows, "wait_seconds", 0.01)
    flows.slots._value = 0
    busy = site.get("/flows/supply-chain/metrics")
    assert busy.status_code == 429 and busy.headers["Retry-After"]
    assert site.get("/flows").status_code == site.get("/flows/supply-chain").status_code == 200
    for path in PATHS[:2]:
        # A fresh one each time: a request is a loop of its own here, and a wait binds to one.
        object.__setattr__(flows, "looks", asyncio.Semaphore(0))
        busy = site.get(path)
        assert busy.status_code == 429 and busy.headers["Retry-After"]


# -- the trail -------------------------------------------------------------------------


def test_each_read_is_one_event_of_names_and_counts(site: Site) -> None:
    for path in PATHS:
        assert site.get(path).status_code == 200
    listed, looked, read, past = site.served.events()
    for event in (listed, looked, read, past):
        assert (event["event"], event["action"]) == ("data_access", "read")
        assert (event["actor"], event["tenant"], event["roles"]) == ("reader", "t", ["dpo"])
        assert event["database"] == "tedarik" and event["change"] == ""
    assert set(listed["flow"].split(",")) == {"supply-chain", "work-orders"}
    assert listed["row_count"] == 0 and "mrp_workorder" in listed["table"]
    assert looked["flow"] == read["flow"] == "supply-chain" and looked["row_count"] == 0
    assert read["table"] == ",".join(SUPPLY.flow.tables)
    assert read["row_count"] == 1 + 7 * 4 + 8 * 2 + 3
    # Of eight moments: what counts, and by stage what stands and what entered.
    assert (past["flow"], past["table"]) == (read["flow"], read["table"])
    assert past["row_count"] == 8 * (1 + 7 * 2) and past.keys() == read.keys()
    trail = json.dumps([listed, looked, read, past])
    for never in ("SELECT", "cancel", "3800", "2026-05-31", "amount"):
        assert never not in trail, never


def test_a_read_that_was_refused_leaves_no_event_of_a_read(site: Site) -> None:
    site.get("/flows/nope")
    site.get("/flows/supply-chain/metrics", to="2020-01-01")
    assert site.served.events() == []
