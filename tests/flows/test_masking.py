"""Who may read a flow while columns are masked: decided flow by flow, by what each reads.

On the single app (its lifespan, authentication, live masking labels and audit trail), over
the supply world on DuckDB. The table, the callers and the labels are those of
``docs/plans/flows/spike/masking/THRESHOLDS.md``, worked out by hand before the rule was
chosen; ``trial.py`` beside it is what the rule was chosen by.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
import threading
from collections.abc import Iterator, Mapping
from functools import cache
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import (
    EVER,
    FIXTURES,
    BindingDuckDb,
    Served,
    ask,
    load_world,
)
from truejoin.adapters.inbound.cli import flows as cli
from truejoin.adapters.inbound.http.app import create_app, runtime_of
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.application.flows.service import Flows
from truejoin.application.settings import RuntimeEnv
from truejoin.bootstrap import build_container
from truejoin.domain.catalog.catalog import (
    CatalogStatus,
    ColumnCatalogEntry,
    DatabaseCatalog,
    TableCatalogEntry,
)
from truejoin.ports.flow_sql import FlowSqlError

WORLD = load_world("tedarik")
SUPPLY = WORLD.flows["supply-chain"]
#: The same without its amount: it reads no masked column.
PLAIN = changed(SUPPLY, name="supply-plain", measures={})
WORK = WORLD.flows["work-orders"]
FLOWS = (SUPPLY, PLAIN, WORK)
NAMES = tuple(flow.name for flow in FLOWS)

L_NAMES = {"res_partner": {"name": "person_name"}}
L_MONEY = {**L_NAMES, "purchase_order": {"amount_total": "money"}}
MASKING = {
    "enabled": True,
    "rules": {"money": "null", "person_name": "redact", "sensitive_date": "null"},
    "by_role": {"finance": {"person_name": "redact"}, "clerk": {"money": "null"}},
    "exempt_roles": ["auditor"],
}
RULES = {"purchase_order": [{"column": "state", "value": "done"}]}
KEYS: dict[str, dict[str, Any]] = {
    "okur": {"permissions": ["read"]},
    "finans": {"permissions": ["read"], "roles": ["finance"]},
    "denetci": {"permissions": ["read"], "roles": ["auditor"]},
    "admin": {"permissions": ["all"]},
    "ruled": {"permissions": ["read"], "row_filters": RULES},
    "ruled-exempt": {"permissions": ["read"], "roles": ["auditor"], "row_filters": RULES},
    # Several roles: the first with rules of its own decides, and one exempt role is enough.
    "finance-clerk": {"permissions": ["read"], "roles": ["guest", "finance", "clerk"]},
    "clerk-finance": {"permissions": ["read"], "roles": ["guest", "clerk", "finance"]},
    "clerk-auditor": {"permissions": ["read"], "roles": ["clerk", "auditor"]},
}
AUTH = {
    "enabled": True,
    "api_keys": [{"key": f"k-{name}", "name": name, **key} for name, key in KEYS.items()],
}
#: What a refusal must hold none of: a column a flow reads, a type, SQL, a value.
NEVER = ("amount", "money", "date_", "person_name", "SELECT", "cancel", "3800")
WINDOWS = (
    {"from": "2026-01-01", "to": "2026-05-01"},
    {"from": "2026-05-01", "to": "2026-06-15"},
    {"from": "2026-01-01", "to": "2027-01-01"},
)

Labels = Mapping[str, Mapping[str, str]]


def catalog(database: str, labels: Labels, status: CatalogStatus) -> DatabaseCatalog:
    tables = {
        table: TableCatalogEntry(
            table_name=table,
            columns=[
                ColumnCatalogEntry(name=column, data_type="text", semantic_type=semantic)
                for column, semantic in columns.items()
            ],
        )
        for table, columns in labels.items()
    }
    return DatabaseCatalog(database_name=database, tables=tables, status=status)


@cache
def kept_flows() -> Path:
    """The three flows as certifying leaves them, once: who may read them is asked later."""
    served = Served(Path(tempfile.mkdtemp()), "tedarik")
    for flow in FLOWS:
        asyncio.run(served.flows.certify(flow, "tedarik", by="ayse"))
    return served.folder


class Installation:
    """The server, and the container of the commands beside it: one folder is all they share."""

    def __init__(self, folder: Path, labels: Labels | None, least: int = 1, **core: Any) -> None:
        core = {"masking": MASKING, **core}
        self.served = Served(folder, "tedarik", least=least, auth=AUTH, **core)
        if labels is not None:
            self.save("tedarik", labels)
        shutil.copytree(kept_flows(), self.served.folder)

    def save(
        self, database: str, labels: Labels, status: CatalogStatus = CatalogStatus.approved
    ) -> None:
        self.served.container.repository.save(catalog(database, labels, status))

    def running(self) -> TestClient:
        settings, factory = self.served.settings, self.served.factory
        app = create_app(
            container_factory=lambda: build_container(settings, gateway_factory=factory),
            env=RuntimeEnv(),
        )
        return TestClient(app)

    def refusals(self) -> list[dict[str, Any]]:
        return [event for event in self.served.events() if event.get("status") == 403]


def get(client: TestClient, who: str, path: str = "", **params: str) -> Any:
    if path.endswith("/metrics"):
        params = {**EVER, **params}
    if path.endswith("/history"):
        params = {"to": "2026-07-01", **params}
    return client.get(f"/api/v1/flows{path}", headers={"X-API-Key": f"k-{who}"}, params=params)


def listed(client: TestClient, who: str, **params: str) -> set[str]:
    said = get(client, who, **params)
    assert said.status_code == 200, said.text
    return {flow["name"] for flow in said.json()["flows"]}


def readable(client: TestClient, who: str, **params: str) -> set[str]:
    """The flows ``who`` is served, which the list, a look and the figures agree on."""
    names = listed(client, who, **params)
    for name in NAMES:
        for path in (f"/{name}", f"/{name}/metrics", f"/{name}/history"):
            expected = 200 if name in names else 403
            if expected == 200 and path == "/work-orders/history":
                expected = 409  # of today's states: it may be read, and has no history
            said = get(client, who, path, **params)
            assert said.status_code == expected, (who, path, said.text)
    return names


def refused_everywhere(client: TestClient, who: str, **params: str) -> None:
    for path in (
        "",
        *(f"/{name}{rest}" for name in NAMES for rest in ("", "/metrics", "/history")),
    ):
        said = get(client, who, path, **params)
        assert said.status_code == 403, (who, path, said.text)


@pytest.fixture
def money(tmp_path: Path) -> Iterator[tuple[Installation, TestClient]]:
    here = Installation(tmp_path, L_MONEY)
    with here.running() as client:
        yield here, client


# -- the table -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("who", "may"),
    [
        ("okur", {"supply-plain", "work-orders"}),
        ("finans", {"supply-chain", "supply-plain", "work-orders"}),
        ("denetci", {"supply-chain", "supply-plain", "work-orders"}),
    ],
)
def test_who_is_served_which_flow(money, who: str, may: set[str]) -> None:
    _, client = money
    assert readable(client, who) == may


@pytest.mark.parametrize(
    ("who", "sees_amounts"),
    [("finance-clerk", True), ("clerk-finance", False), ("clerk-auditor", True)],
)
def test_several_roles_are_resolved_as_on_the_table_routes(
    money, who: str, sees_amounts: bool
) -> None:
    _, client = money
    # The object the table routes mask by, asked as they ask it (``Governance.masking``).
    masking = runtime_of(client.app).maskings["tedarik"]
    masks = masking.masks_for("purchase_order", KEYS[who]["roles"])
    assert ("amount_total" not in masks) == sees_amounts
    assert ("supply-chain" in readable(client, who)) == sees_amounts


def test_no_window_gives_a_masked_caller_a_figure_of_a_flow_over_what_is_masked(money) -> None:
    _, client = money
    for day in range(1, 31):
        said = get(client, "okur", "/supply-chain/metrics", to=f"2026-06-{day:02d}")
        assert said.status_code == 403 and set(said.json()) == {"detail"}
    for none in ({"to": "1800-01-01"}, {"to": "2026-06-01T00:00:00+03:00"}):  # refused first
        for path in ("/supply-chain/metrics", "/supply-chain/history"):
            assert get(client, "okur", path, **none).status_code == 403
    assert "supply-chain" not in get(client, "okur").text


def test_a_flow_closed_to_a_caller_is_not_asked_of_the_source(tmp_path: Path) -> None:
    here = Installation(tmp_path, L_MONEY)
    with here.running() as client:
        here.served.factory.accounts.clear()
        for path in ("/supply-chain", "/supply-chain/metrics", "/supply-chain/history"):
            assert get(client, "okur", path).status_code == 403
        assert here.served.factory.accounts == []


@pytest.mark.parametrize("who", ["ruled", "ruled-exempt"])
def test_a_caller_with_row_rules_is_refused_whatever_the_flow_reads(money, who: str) -> None:
    here, client = money
    refused_everywhere(client, who)
    assert {event["actor"] for event in here.refusals()} == {who}


def test_masking_that_no_flow_meets_closes_none(tmp_path: Path) -> None:
    """The finding: with masking on, the administrator could read no flow at all."""
    here = Installation(tmp_path, L_NAMES)
    with here.running() as client:
        for who in ("admin", "okur"):
            assert readable(client, who) == set(NAMES)
            said = get(client, who, "/supply-chain/metrics").json()
            assert said["measures"]["amount"]["amount"]["delivered"]["value"] > 0


def test_a_table_the_catalog_labels_nothing_of_has_nothing_masked(tmp_path: Path) -> None:
    # Only another table is labelled; the flow of work orders is over one with no label.
    here = Installation(tmp_path, {"purchase_order": {"amount_total": "money"}})
    with here.running() as client:
        assert "work-orders" in readable(client, "okur")


# -- what cannot be decided ------------------------------------------------------------


@pytest.mark.parametrize("state", ["none", "draft", "labels nothing"])
def test_a_masked_caller_is_refused_where_nothing_is_labelled(tmp_path: Path, state: str) -> None:
    here = Installation(tmp_path, None)
    if state == "draft":
        here.save("tedarik", L_NAMES, CatalogStatus.draft)
    if state == "labels nothing":
        here.save("tedarik", {"purchase_order": {}})
    with here.running() as client:
        refused_everywhere(client, "okur")
        assert readable(client, "denetci") == set(NAMES)


def test_a_masked_caller_is_refused_there_also_when_no_flow_is_kept(tmp_path: Path) -> None:
    here = Installation(tmp_path, None)
    for file in here.served.folder.glob("*.yaml"):
        file.unlink()
    with here.running() as client:
        assert get(client, "okur").status_code == 403
        assert listed(client, "denetci") == set()


@pytest.mark.parametrize(
    "labels",
    [
        {**L_NAMES, "PURCHASE_ORDER": {"AMOUNT_TOTAL": "money"}},
        {**L_NAMES, "purchase_order": {"Amount_Total": "money"}},
        # Two spellings of one table: neither hides the other.
        {
            **L_NAMES,
            "purchase_order": {"name": "code"},
            "Purchase_Order": {"AMOUNT_TOTAL": "money"},
        },
    ],
)
def test_a_label_in_another_case_closes_the_flow_all_the_same(
    tmp_path: Path, labels: Labels
) -> None:
    here = Installation(tmp_path, labels)
    with here.running() as client:
        assert readable(client, "okur") == {"supply-plain", "work-orders"}
        assert readable(client, "finans") == set(NAMES)


def test_a_flow_that_cannot_be_written_is_not_given_to_a_masked_caller(
    tmp_path: Path, monkeypatch
) -> None:
    def refuse(self: SqlglotFlowCompiler, *args: Any, **more: Any) -> Any:
        raise FlowSqlError("SELECT amount_total")

    here = Installation(tmp_path, L_NAMES)
    with here.running() as client:
        monkeypatch.setattr(SqlglotFlowCompiler, "compile", refuse)
        assert listed(client, "okur") == set()
        said = get(client, "okur", "/work-orders/metrics")
        assert said.status_code == 409 and "certified again" in said.text
        assert "SELECT" not in said.text


# -- labels that change while the server runs ------------------------------------------


def relabel(client: TestClient, database: str, table: str, column: str, semantic: str) -> None:
    """What a reviewer does in the console: edit the draft, approve it."""
    admin = {"X-API-Key": "k-admin"}
    path = f"/api/v1/catalog/{database}"
    edited = client.patch(
        f"{path}/draft/tables/{table}/columns/{column}",
        json={"semantic_type": semantic},
        headers=admin,
    )
    assert edited.status_code == 200, edited.text
    approved = client.post(f"{path}/approve", json={}, headers=admin)
    assert approved.status_code == 200, approved.text


def test_a_catalog_approved_later_closes_a_flow_at_the_next_read(tmp_path: Path) -> None:
    here = Installation(tmp_path, {**L_MONEY, "purchase_order": {
        "amount_total": "money", "date_planned": "timestamp",
    }})  # fmt: skip
    with here.running() as client:
        assert "supply-plain" in readable(client, "okur")
        # As another process leaves it: a draft on the disk changes nothing until approved.
        draft = catalog(
            "tedarik",
            {**L_NAMES, "purchase_order": {"amount_total": "money", "date_planned": "timestamp"}},
            CatalogStatus.draft,
        )
        here.served.container.repository.save(draft)
        assert "supply-plain" in readable(client, "okur")
        relabel(client, "tedarik", "purchase_order", "date_planned", "sensitive_date")
        assert readable(client, "okur") == {"work-orders"}
        assert readable(client, "denetci") == set(NAMES)


@pytest.fixture
def stored(tmp_path: Path, monkeypatch) -> dict[str, Any]:
    monkeypatch.setenv("TRUEJOIN_SECRET_KEY", Fernet.generate_key().decode())
    return {"database_store": {"path": str(tmp_path / "databases.json")}}


def attach(client: TestClient, name: str) -> None:
    body = {
        "name": name,
        "type": "postgresql",
        "database": "tedarik",
        "username": "u",
        "password": "p",
    }
    added = client.post("/api/v1/databases", json=body, headers={"X-API-Key": "k-admin"})
    assert added.status_code in (200, 201), added.text


def test_a_database_added_later_is_judged_by_its_own_labels(tmp_path: Path, stored) -> None:
    here = Installation(tmp_path, L_NAMES, **stored)
    here.save("later", L_MONEY)
    with here.running() as client:
        attach(client, "later")
        assert readable(client, "okur", database="later") == {"supply-plain", "work-orders"}
        assert readable(client, "okur", database="tedarik") == set(NAMES)
        gone = client.delete("/api/v1/databases/later", headers={"X-API-Key": "k-admin"})
        assert gone.status_code in (200, 204), gone.text
        assert get(client, "okur", database="later").status_code == 404


def test_a_database_added_with_no_catalog_opens_once_one_is_approved(
    tmp_path: Path, stored
) -> None:
    here = Installation(tmp_path, L_NAMES, **stored)
    with here.running() as client:
        attach(client, "later")
        refused_everywhere(client, "okur", database="later")
        here.save("later", {"purchase_order": {"amount_total": "code"}}, CatalogStatus.draft)
        refused_everywhere(client, "okur", database="later")
        relabel(client, "later", "purchase_order", "amount_total", "money")
        assert readable(client, "okur", database="later") == {"supply-plain", "work-orders"}
        assert readable(client, "okur", database="tedarik") == set(NAMES)


def test_what_was_judged_is_what_is_read(tmp_path: Path, monkeypatch) -> None:
    """Another definition certified under the name while a read of it is on its way."""
    here = Installation(tmp_path, L_MONEY)
    kept_as, asked = Flows.kept_as, []

    def replaced_after_the_first(self: Flows, name: str) -> Any:
        found = kept_as(self, name)
        asked.append(name)
        if len(asked) == 1:
            worse = changed(SUPPLY, name="supply-plain")
            for file in here.served.folder.glob("*.yaml"):
                file.unlink()
            here.served.flows.store.save(
                worse.certify(by="ayse", at=found.flow.certification.at),
                found.fingerprint,
                found.flow.certification.at,
            )
        return found

    with here.running() as client:
        monkeypatch.setattr(Flows, "kept_as", replaced_after_the_first)
        said = get(client, "okur", "/supply-plain/metrics")
        assert said.status_code == 200 and said.json()["measures"] == {}, said.text
        assert get(client, "okur", "/supply-plain/metrics").status_code == 403


# -- what is served holds nothing of what is masked ------------------------------------


def test_masked_values_change_no_figure_that_is_served(money) -> None:
    here, client = money

    def figures(who: str) -> dict[tuple[str, int], Any]:
        said = {
            (name, n): get(client, who, f"/{name}/metrics", **window).json()
            for name in sorted(listed(client, who))
            for n, window in enumerate(WINDOWS)
        }
        for one in said.values():  # the moves come in the source's order, which is any
            one["transitions"].sort(key=lambda move: (move["from"], move["to"]))
        return said

    served, everything = figures("okur"), figures("denetci")
    assert len(served) == 2 * len(WINDOWS)
    here.served.change("UPDATE purchase_order SET amount_total = amount_total * 2")
    here.served.change("UPDATE res_partner SET name = 'x' || name")
    assert figures("okur") == served
    # And it would have been seen: the flow that is closed to them did change.
    after = figures("denetci")
    assert {name for name, n in after if after[name, n] != everything[name, n]} == {"supply-chain"}


@pytest.mark.parametrize("world", ["tedarik", "musteri"])
def test_a_flow_reads_no_column_it_does_not_say_it_reads(world: str) -> None:
    """The rule rests on ``touched``: the figures are the same with every other column gone."""

    async def figures(names: str, without: bool) -> dict[Any, Any]:
        found = load_world(world)
        compiled = SqlglotFlowCompiler().compile(found.flows[names])
        database = BindingDuckDb(found.dialect)
        whole = BindingDuckDb.holding(found)
        for table in found.tables:
            rows = whole._connection.execute(f'SELECT * FROM "{table}"').arrow()
            kept = compiled.touched.get(table, frozenset()) if without else found.columns[table]
            if kept:
                database._connection.register("rows_of", rows)
                named = ", ".join(f'"{column}"' for column in sorted(kept))
                database._connection.execute(
                    f'CREATE TABLE "{table}" AS SELECT {named} FROM rows_of'  # noqa: S608
                )
                database._connection.unregister("rows_of")
        moments = {"at": EVER["to"], **EVER}
        return {
            key: await ask(database, query, **{name: moments[name] for name in query.moments})
            for key, query in compiled.queries.items()
        }

    for name in load_world(world).flows:
        assert asyncio.run(figures(name, True)) == asyncio.run(figures(name, False))


# -- what is said and recorded ---------------------------------------------------------


def test_a_refusal_and_its_event_name_no_column_and_no_value(money) -> None:
    here, client = money
    paths = ("/supply-chain", "/supply-chain/metrics", "/supply-chain/history")
    said = [get(client, "okur", path) for path in paths]
    for refused in said:
        assert refused.status_code == 403
        assert not [word for word in NEVER if word in refused.text]
        assert "masked" in refused.json()["detail"]
    events = here.refusals()
    assert len(events) == 3
    for event in events:
        assert (event["actor"], event["flow"]) == ("okur", "supply-chain")
        assert (event["database"], event["action"]) == ("tedarik", "read")
        assert event["table"] == "" and event["row_count"] is None and event["request_id"]
        assert not [word for word in NEVER if word in json.dumps(event)]


def test_a_refusal_for_want_of_labels_is_an_event_too(tmp_path: Path) -> None:
    here = Installation(tmp_path, None)
    with here.running() as client:
        for path in ("", "/work-orders"):
            assert "no masking labels" in get(client, "okur", path).json()["detail"]
    assert [(e["actor"], e["database"], e.get("flow", "")) for e in here.refusals()] == [
        ("okur", "tedarik", ""),
        ("okur", "tedarik", "work-orders"),
    ]


def test_the_list_records_the_flows_it_named_and_no_other(money) -> None:
    here, client = money
    listed(client, "okur")
    (event,) = [e for e in here.served.events() if e["action"] == "read"]
    assert event["status"] == 200
    assert set(event["flow"].split(",")) == {"supply-plain", "work-orders"}


def test_a_list_writes_no_statement_on_the_servers_loop(tmp_path: Path, monkeypatch) -> None:
    here = Installation(tmp_path, L_MONEY)
    wrote: list[bool] = []
    compile_ = SqlglotFlowCompiler.compile

    def noted(self: SqlglotFlowCompiler, *args: Any, **given: Any) -> Any:
        try:
            asyncio.get_running_loop()
            wrote.append(True)
        except RuntimeError:
            wrote.append(False)
        assert threading.current_thread() is not threading.main_thread()
        return compile_(self, *args, **given)

    with here.running() as client:
        monkeypatch.setattr(SqlglotFlowCompiler, "compile", noted)
        listed(client, "okur")
    assert wrote == [False] * len(FLOWS)


# -- what whoever certifies is told ----------------------------------------------------


def command(here: Installation, name: str, flow: str = "supply-chain") -> str:
    file = str(FIXTURES / "tedarik" / "flows" / f"{flow}.yaml")
    done = CliRunner().invoke(
        cli.flow,
        [name, "-d", "tedarik", "-f", file],
        obj={"container_factory": lambda path: here.served.container},
    )
    assert done.exit_code == 0, done.output
    return done.output


@pytest.mark.parametrize("name", ["check", "certify"])
def test_a_certifier_is_told_who_will_be_refused_the_flow(tmp_path: Path, name: str) -> None:
    here = Installation(tmp_path, {**L_NAMES, "purchase_order": {
        "amount_total": "money", "date_planned": "sensitive_date", "name": "person_name",
    }})  # fmt: skip
    (line,) = [line for line in command(here, name).splitlines() if "masked" in line]
    assert "reads 2 columns that" in line and "no role" in line and "refused" in line
    assert not [word for word in NEVER if word in line]
    here.save("tedarik", L_MONEY)
    assert "reads 1 column that" in command(here, name)
    assert "masked" not in command(here, name, "work-orders")


@pytest.mark.parametrize("name", ["check", "certify"])
@pytest.mark.parametrize("state", ["no catalog", "draft", "masking off", "not by default"])
def test_a_certifier_is_told_nothing_where_nothing_is_masked(
    tmp_path: Path, name: str, state: str
) -> None:
    labels = None if state in ("no catalog", "draft") else L_MONEY
    masking = {
        "masking off": {**MASKING, "enabled": False},
        "not by default": {**MASKING, "rules": {"person_name": "redact"}},
    }.get(state, MASKING)
    here = Installation(tmp_path, labels, masking=masking)
    if state == "draft":
        here.save("tedarik", L_MONEY, CatalogStatus.draft)
    assert "mask" not in command(here, name)


@pytest.mark.parametrize("name", ["check", "certify"])
def test_a_catalog_that_cannot_be_read_stops_no_command(tmp_path: Path, monkeypatch, name) -> None:
    here = Installation(tmp_path, L_MONEY)

    def broken(database: str) -> Any:
        raise ValueError("the catalog of 4711")

    monkeypatch.setattr(here.served.container.repository, "load", broken)
    said = command(here, name)
    assert "note" not in said and "4711" not in said
