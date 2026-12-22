"""``/dashboards``: the console's walk, certify and publish, over HTTP.

The same stand-in Superset and the same world on DuckDB as the commands'
tests: what the console does must come to what ``dashboard auto`` and
``dashboard publish`` come to.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.dashboards.test_commands import AutoStage
from truejoin.adapters.inbound.http.auth import AuthManager
from truejoin.adapters.inbound.http.routes.dashboards import create_dashboards_router
from truejoin.adapters.outbound.dashboards.profile_store import FileProfileStore
from truejoin.application.dashboards.service import Dashboards
from truejoin.application.settings import ApiKeyConfig, AuthConfig, MaskingConfig
from truejoin.domain.gateway.errors import DatabaseNotConfiguredError


class Console:
    def __init__(
        self,
        tmp_path: Path,
        *,
        env: str = "development",
        auth: AuthManager | None = None,
        masking: MaskingConfig | None = None,
    ) -> None:
        self.stage = AutoStage(tmp_path)
        container: Any = self.stage.container
        container.dashboards = Dashboards(
            **{**container.dashboards.__dict__, "store": FileProfileStore(tmp_path / "kept")}
        )
        container.database = self.database
        container.settings = SimpleNamespace(
            settings=SimpleNamespace(
                i18n=SimpleNamespace(default_language="en"), masking=masking or MaskingConfig()
            ),
            superset=SimpleNamespace(url="http://superset.test"),
            databases=[SimpleNamespace(name="erp", type="postgresql")],
        )
        app = FastAPI()
        app.include_router(create_dashboards_router(container, auth, env))
        self.client = TestClient(app)

    @staticmethod
    def database(name: str) -> Any:
        if name != "erp":
            raise DatabaseNotConfiguredError(name)
        return SimpleNamespace(name=name, type="postgresql")

    def step(self, answers: list[dict[str, Any]], **body: Any) -> Any:
        return self.client.post(
            "/dashboards/discover", json={"database": "erp", "answers": answers, **body}
        )

    def walk(self, pick: dict[str, list[int]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Answer every question: as ``pick`` says by its subject, else as assumed."""
        answers: list[dict[str, Any]] = []
        while True:
            said = self.step(answers)
            assert said.status_code == 200, said.text
            data = said.json()
            question = data["question"]
            if question is None:
                return answers, data
            picked = pick.get(question["about"], question["assumed"])
            answers.append(answer(question, picked))

    def certify(self, answers: list[dict[str, Any]], digest: str) -> Any:
        return self.client.post(
            "/dashboards/certify", json={"database": "erp", "answers": answers, "digest": digest}
        )


def answer(question: dict[str, Any], picked: list[int]) -> dict[str, Any]:
    return {
        "about": question["about"],
        "choices": len(question["choices"]),
        "picked": picked,
        "labels": [question["choices"][i]["label"] for i in picked],
    }


@pytest.fixture
def console(tmp_path: Path) -> Console:
    return Console(tmp_path)


def test_the_overview_says_what_there_is(console: Console) -> None:
    data = console.client.get("/dashboards").json()
    assert data["superset"] is True and data["may_change"] is True
    assert data["databases"] == [
        {"name": "erp", "type": "postgresql", "dialect": "postgres", "connection": "main"}
    ]
    assert data["profiles"] == []


def test_the_walk_asks_one_question_at_a_time_then_checks(console: Console) -> None:
    first = console.step([]).json()
    assert first["survey"]["tables_seen"] == 8
    assert first["survey"]["candidates"][0]["table"] == "sale_order_line"
    assert first["question"]["ask"] == "Which values of state count?"
    assert first["question"]["choices"][0] == {"label": "sale", "effect": "6 rows, comes to 2,100"}
    assert first["asked"] == []

    # sale; divide by the rate; the breakdowns as ticked: what the CLI's test answers.
    answers, done = console.walk({"rows": [0], "measure": [1]})
    assert [a["about"] for a in answers][-1] == "breakdowns"
    assert done["can_certify"] is True and done["stops"] == []
    assert done["table"] == "sale_order_line"
    roles = {r["name"]: r for r in done["profile"]["roles"]}
    assert (
        roles["measure_1"]["expr"] == "f.price_subtotal / COALESCE(NULLIF(d.currency_rate, 0), 1)"
    )
    assert roles["measure_1"]["evidence"] == "human"
    assert {"expr": "d.state = 'sale'", "evidence": "human"} in done["profile"]["filters"]
    assert any(
        c["name"] == "header_matches_lines" and c["outcome"] == "pass" for c in done["checks"]
    )
    assert len(done["asked"]) == len(answers)


def test_an_answer_for_another_question_is_refused(console: Console) -> None:
    wrong = console.step([{"about": "date", "choices": 3, "picked": [0]}])
    assert wrong.status_code == 409 and "Start again" in wrong.json()["detail"]
    first = console.step([]).json()["question"]
    out_of_range = console.step(
        [
            {
                "about": first["about"],
                "choices": len(first["choices"]),
                "picked": [99],
                "labels": ["x"],
            }
        ]
    )
    assert out_of_range.status_code == 422
    nothing = console.step(
        [{"about": first["about"], "choices": len(first["choices"]), "picked": []}]
    )
    assert nothing.status_code == 422


def test_an_answer_is_for_the_choice_that_was_picked_not_for_its_place(console: Console) -> None:
    question = console.step([]).json()["question"]
    picked = answer(question, [0])
    assert console.step([picked]).status_code == 200
    # The list came back in another order: what was first is not what was picked.
    moved = console.step([{**picked, "labels": [question["choices"][1]["label"]]}])
    assert moved.status_code == 409 and "Start again" in moved.json()["detail"]
    assert console.step([{**picked, "labels": []}]).status_code == 409


def test_only_the_profile_that_was_shown_is_certified(console: Console) -> None:
    answers, _ = console.walk({"rows": [0], "measure": [1]})
    refused = console.certify(answers, "another")
    assert refused.status_code == 409 and "Start again" in refused.json()["detail"]
    assert console.client.get("/dashboards").json()["profiles"] == []


def test_a_caller_something_is_withheld_from_is_refused_everywhere(tmp_path: Path) -> None:
    rules = {"sale_order": [{"column": "team_id", "value": 1}]}
    auth = AuthManager(
        AuthConfig(
            enabled=True,
            api_keys=[
                ApiKeyConfig(key="k-all", name="all", permissions=["all"]),
                ApiKeyConfig(key="k-ruled", name="ruled", permissions=["all"], row_filters=rules),
                ApiKeyConfig(key="k-dpo", name="dpo", permissions=["all"], roles=["dpo"]),
            ],
        )
    )

    def said(console: Console, key: str) -> set[int]:
        client, headers = console.client, {"X-API-Key": key}
        which = {"name": "none", "database": "erp"}
        return {
            client.get("/dashboards", headers=headers).status_code,
            client.delete("/dashboards/profiles/none", headers=headers).status_code,
            *(
                client.post(f"/dashboards/{path}", json=body, headers=headers).status_code
                for path, body in {
                    "discover": {"database": "erp"},
                    "certify": {"database": "erp", "digest": "x"},
                    "status": which,
                    "publish": which,
                    "unpublish": which,
                }.items()
            ),
        }

    plain = Console(tmp_path, auth=auth)
    assert said(plain, "k-ruled") == {403}
    assert 403 not in said(plain, "k-all")
    masked = Console(
        tmp_path,
        auth=auth,
        masking=MaskingConfig(enabled=True, rules={"email": "redact"}, exempt_roles=["dpo"]),
    )
    assert said(masked, "k-all") == {403}
    assert 403 not in said(masked, "k-dpo")


def test_too_many_breakdowns_are_refused(console: Console) -> None:
    answers, _ = console.walk({"rows": [0], "measure": [1]})
    question = console.step(answers[:-1]).json()["question"]
    answers[-1] = answer(question, list(range(min(5, len(question["choices"])))))
    assert len(answers[-1]["picked"]) == 5
    assert console.step(answers).status_code == 422


def test_a_stop_is_not_certified(console: Console) -> None:
    # Left as it is, an amount in several currencies is stopped by the unit check.
    answers, done = console.walk({"rows": [0], "measure": [0]})
    assert done["can_certify"] is False and "unit_mixed" in done["stops"]
    refused = console.certify(answers, done["profile"]["digest"])
    assert refused.status_code == 409 and "unit_mixed" in refused.json()["detail"]
    open_question = console.certify(answers[:1], done["profile"]["digest"])
    assert open_question.status_code == 409


def test_certify_publish_status_unpublish_forget(console: Console) -> None:
    answers, done = console.walk({"rows": [0], "measure": [1]})
    certified = console.certify(answers, done["profile"]["digest"])
    assert certified.status_code == 200, certified.text
    kept = certified.json()
    assert kept["status"] == "certified" and kept["certified"]["by"] == "console"
    assert kept["certified"]["questions_asked"] == 2
    assert [p["name"] for p in console.client.get("/dashboards").json()["profiles"]] == [
        kept["name"]
    ]
    assert console.stage.events[-1].change == f"profile certified {kept['digest']}"

    which = {"name": kept["name"], "database": "erp"}
    before = console.client.post("/dashboards/status", json=which).json()
    assert before["published"] is False and before["url"] is None and before["charts"] > 0

    published = console.client.post("/dashboards/publish", json={**which, "title": "Sales"})
    assert published.status_code == 200, published.text
    report = published.json()
    # The figures worked out by hand, as the CLI's test has them.
    assert report["created"] is True and report["figures"]["total_1"] == 6000
    assert report["figures"]["rows"] == 6
    assert console.stage.events[-1].change == f"dashboard publish {report['url']}"

    after = console.client.post("/dashboards/status", json={**which, "title": "Sales"}).json()
    assert after["published"] is True and after["url"] == report["url"]
    assert after["title"] == "Sales" and after["differences"] == [] and after["changes"] == []

    again = console.client.post("/dashboards/publish", json={**which, "title": "Sales"}).json()
    assert again["created"] is False

    assert console.client.post("/dashboards/unpublish", json=which).json() == {"removed": True}
    assert console.client.post("/dashboards/unpublish", json=which).json() == {"removed": False}
    assert console.client.delete(f"/dashboards/profiles/{kept['name']}").json() == {
        "forgotten": kept["name"]
    }
    assert console.client.get("/dashboards").json()["profiles"] == []
    assert console.client.post("/dashboards/status", json=which).status_code == 404


def test_unknown_names_are_404(console: Console) -> None:
    assert console.step([], database="nope").status_code == 404
    which = {"name": "nope", "database": "erp"}
    assert console.client.post("/dashboards/status", json=which).status_code == 404


def test_without_authentication_outside_development_nothing_is_written(tmp_path: Path) -> None:
    console = Console(tmp_path, env="production")
    assert console.client.get("/dashboards").json()["may_change"] is False
    answers, done = console.walk({"rows": [0], "measure": [1]})
    refused = console.certify(answers, done["profile"]["digest"])
    assert refused.status_code == 409


def test_the_walk_reads_the_approved_catalog_and_says_so(console: Console) -> None:
    from tests.dashboards.test_catalog import catalog
    from truejoin.domain.catalog.catalog import CatalogStatus

    console.stage.catalog = catalog()
    said = console.step([]).json()
    # The odoo world declares sale_order.team_id: the catalog needs to add nothing.
    assert "Truejoin's approved catalog was read: 0 link(s)" in " ".join(said["survey"]["notes"])

    console.stage.catalog = catalog(status=CatalogStatus.draft)
    said = console.step([]).json()
    assert any("is a draft: not read" in note for note in said["survey"]["notes"])

    console.stage.catalog = None
    said = console.step([]).json()
    assert not [note for note in said["survey"]["notes"] if "catalog" in note.lower()]
