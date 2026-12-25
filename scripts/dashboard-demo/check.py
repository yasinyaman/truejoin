"""From a database to a Superset dashboard through the console's routes: `make dashboard-demo-check`.

Run against a started `scripts/dashboard-demo/docker-compose.yml`. It does what
a person does on the console, over the same routes: defines the database on
its Databases page, then on its Dashboards page answers
each question as it comes, certifies, publishes, and then checks what it did
from outside, against the sales database itself (through psql in its
container) and Superset's own API. Then it takes the dashboard away again.
Standard library only.

    python3 scripts/dashboard-demo/check.py   # DEMO_URL, DEMO_SUPERSET_URL say where
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).parent
BASE = os.environ.get("DEMO_URL", "http://127.0.0.1:8000")
SUPERSET = os.environ.get("DEMO_SUPERSET_URL", "http://127.0.0.1:8088")
KEY = re.search(r"- key: (\S+)", (HERE / "console.yaml").read_text(encoding="utf-8"))[1]  # type: ignore[index]
PREFIX = "/api/v1"
TITLE = "Satış (check)"
#: The sales database as it is typed on the console's Databases page: Truejoin's own
#: account, which reads the catalog and asks for counts and sums.
SATIS = {
    "name": "satis",
    "type": "postgresql",
    "host": "db",
    "port": 5432,
    "database": "satis",
    "username": "satis_tj",
    "password": "satis_tj",
}
#: The breakdowns the README suggests: product group, customer segment, city, sales rep.
BREAKDOWNS = ("t2.ad", "t3.segment", "t4.ad", "t6.ad_soyad")


def call(
    path: str, body: dict | None = None, *, base: str = BASE, headers: dict | None = None
) -> tuple[int, dict]:
    sent = {"Content-Type": "application/json", **(headers or {})}
    if base == BASE:
        sent["X-API-Key"] = KEY
    method = "DELETE" if body == {"_delete": True} else None
    data = None if body is None or method else json.dumps(body).encode()
    request = urllib.request.Request(base + path, data=data, headers=sent, method=method)
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as e:
        text = e.read().decode()
        try:
            return e.code, json.loads(text)
        except ValueError:
            return e.code, {"detail": text}


def ok(path: str, body: dict | None = None) -> dict:
    status, data = call(PREFIX + path, body)
    assert status in (200, 201), f"{path} answered {status}: {data}"
    return data


def source(sql: str) -> str:
    """One value, asked of the sales database itself, not through Truejoin."""
    out = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(HERE / "docker-compose.yml"),
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "demo",
            "-d",
            "satis",
            "-tAc",
            sql,
        ],  # fmt: skip
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.strip()


def reads(group: str) -> str:
    """What a group of the menu is broken down by: "By İl: t4.ad (12 values)" -> t4.ad."""
    return group.split(": ", 1)[-1].rsplit(" (", 1)[0]


def answer(question: dict) -> list[int]:
    """What a person picks: confirmed orders, the order's date, and of the menu the
    ticked totals and the amount by the README's four breakdowns."""
    labels = [c["label"] for c in question["choices"]]
    if question["about"] == "menu":
        amount = labels[0].removesuffix(", in total")
        return [
            i
            for i, c in enumerate(question["choices"])
            if (i in question["assumed"] and not c["group"].startswith("By "))
            or (reads(c["group"]) in BREAKDOWNS and c["label"].startswith(f"{amount} by "))
        ]
    if question["about"] == "currency":
        return [labels.index("TRY")]
    if question["one_or_more"]:
        return [labels.index("onaylandi")]
    return [question["assumed"][0] if question["assumed"] else 0]


def walk() -> tuple[list[dict], dict, dict]:
    answers: list[dict] = []
    asked: list[str] = []
    labels: dict[str, list[str]] = {}
    for _ in range(20):
        data = ok("/dashboards/discover", {"database": "satis", "answers": answers})
        assert len(data["asked"]) == len(answers), data["asked"]
        question = data["question"]
        if question is None:
            return answers, data, labels
        asked.append(question["ask"])
        labels[question["about"]] = [
            c["group"] or c["label"]
            for c in question["choices"]  # the menu: by subject
        ]
        picked = answer(question)
        answers.append(
            {
                "about": question["about"],
                "choices": len(question["choices"]),
                "picked": picked,
                "labels": [question["choices"][i]["label"] for i in picked],
            }
        )
    raise AssertionError(f"still asking after {asked}")


def superset_session() -> dict:
    status, data = call(
        "/api/v1/security/login",
        {"username": "admin", "password": "admin", "provider": "db", "refresh": True},
        base=SUPERSET,
    )
    assert status == 200, f"Superset login answered {status}: {data}"
    return {"Authorization": f"Bearer {data['access_token']}"}


def main() -> None:
    checks: list[str] = []

    # The database is defined in the console, as a person does on its Databases page.
    if any(d["name"] == "satis" for d in ok("/databases")["databases"]):
        ok("/databases/satis", {"_delete": True})  # a run before this one: start clean
    status, refused = call(f"{PREFIX}/databases/test", {**SATIS, "password": "wrong"})
    assert status != 200, (status, refused)
    ok("/databases/test", SATIS)
    ok("/databases", SATIS)
    listed = ok("/databases")["databases"]
    assert [(d["name"], d["state"]) for d in listed] == [("satis", "connected")], listed
    assert not {"password", "readonly_password"} & set(listed[0]), listed  # never sent back
    checks.append("satis defined from the console: a wrong password refused, then connected")

    overview = ok("/dashboards")
    assert overview["superset"] is True and overview["may_change"] is True, overview
    assert [d["name"] for d in overview["databases"]] == ["satis"], overview
    for kept in overview["profiles"]:  # a run before this one: start clean
        ok("/dashboards/unpublish", {"name": kept["name"], "database": "satis"})
        ok(f"/dashboards/profiles/{kept['name']}", {"_delete": True})
    checks.append("the console's dashboards routes answer, Superset configured")

    status, refused = call(f"{PREFIX}/dashboards/discover", {"database": "satis", "answers": []})
    assert status == 200 and refused["question"]["about"] == "rows", refused
    status, wrong = call(
        f"{PREFIX}/dashboards/discover",
        {"database": "satis", "answers": [{"about": "date", "choices": 2, "picked": [0]}]},
    )
    assert status == 409, (status, wrong)
    checks.append("an answer for another question is refused (409)")

    answers, done, labels = walk()
    # No link question: siparis.personel_id declares no key, the approved catalog says it.
    assert [a["about"] for a in answers] == ["rows", "date", "currency", "menu"], answers
    notes = done["survey"]["notes"]
    assert any(
        n.startswith("Truejoin's approved catalog was read")
        and "siparis.personel_id -> personel.id" in n
        for n in notes
    ), notes
    joins = {j["table"]: j["evidence"] for j in done["profile"]["joins"]}
    assert joins["personel"] == "catalog", joins
    for named in ("Satış temsilcisi: t6.ad_soyad", "Ürün grubu: t2.ad", "İl: t4.ad"):
        assert any(g.startswith(f"By {named} (") for g in labels["menu"]), set(labels["menu"])
    checks.append(
        "the approved catalog read: the sales rep linked by it (not declared), its names offered"
    )
    assert done["can_certify"] is True and done["stops"] == [], done["checks"]
    drawn = [c for row in done["preview"]["rows"] for c in row]
    assert all(c["read"] and c["points"] for c in drawn), drawn
    previewed = {c["title"]: c["points"][0][1][0] for c in drawn if c["type"] == "big_number"}
    roles = {r["name"]: r["expr"] for r in done["profile"]["roles"]}
    assert sorted(v for k, v in roles.items() if k.startswith("dimension_")) == sorted(BREAKDOWNS)
    assert roles["date"] == "d.siparis_tarihi" and roles["measure_1"] == "f.tutar", roles
    assert {"expr": "d.durum = 'onaylandi'", "evidence": "human"} in done["profile"]["filters"]
    checks.append("three questions asked and answered; the draft's checks pass")

    kept = ok(
        "/dashboards/certify",
        {"database": "satis", "answers": answers, "digest": done["profile"]["digest"]},
    )
    assert kept["status"] == "certified" and kept["certified"]["by"] == "admin", kept
    listed = [p["name"] for p in ok("/dashboards")["profiles"]]
    assert listed == [kept["name"]], listed
    checks.append(f"certified by admin and kept as {kept['name']}")

    which = {"name": kept["name"], "database": "satis", "title": TITLE}
    if ok("/dashboards/status", which)["published"]:
        # Left by a run whose profile was forgotten (forgetting leaves Superset as it is).
        assert ok("/dashboards/unpublish", which) == {"removed": True}
    before = ok("/dashboards/status", which)
    assert before["published"] is False, before
    report = ok("/dashboards/publish", which)
    assert report["created"] is True and report["compared"] is True, report

    # What Superset computed, against the database asked directly.
    confirmed = (
        "from siparis_kalemi f join siparis d on d.id = f.siparis_id where d.durum = 'onaylandi'"
    )
    amount = Decimal(source(f"select sum(f.tutar) {confirmed}"))
    lines = int(source(f"select count(*) {confirmed}"))
    orders = int(source(f"select count(distinct d.id) {confirmed}"))
    figures = report["figures"]
    assert Decimal(str(figures["total_1"])) == amount, (figures["total_1"], amount)
    assert (figures["rows"], figures["documents"]) == (lines, orders), figures
    # The preview before certifying said the same.
    assert {float(amount), lines, orders} <= set(previewed.values()), previewed
    checks.append(
        f"published: {report['charts']} charts; Superset's totals are the database's "
        f"({amount:,} over {lines:,} lines of {orders:,} orders)"
    )

    session = superset_session()
    slug = urllib.parse.urlparse(report["url"]).path.rstrip("/").rsplit("/", 1)[1]
    status, board = call(f"/api/v1/dashboard/{slug}", base=SUPERSET, headers=session)
    assert status == 200 and board["result"]["dashboard_title"] == TITLE, (status, board)
    status, charts = call(f"/api/v1/dashboard/{slug}/charts", base=SUPERSET, headers=session)
    assert status == 200 and len(charts["result"]) == report["charts"], (status, charts)
    after = ok("/dashboards/status", which)
    assert after["published"] and after["url"] == report["url"] and not after["differences"]
    checks.append(f"Superset holds '{TITLE}' with its {len(charts['result'])} charts")

    again = ok("/dashboards/publish", which)
    assert again["created"] is False, again
    checks.append("publishing again updates the same dashboard")

    # A second dashboard over the same profile: other questions, a name of its own.
    step = ok("/dashboards/discover", {"database": "satis", "answers": answers[:-1]})
    menu = step["question"]["choices"]
    segment = [i for i, c in enumerate(menu) if reads(c["group"]) == "t3.segment"]
    monthly = next(i for i, c in enumerate(menu) if c["label"].endswith(" per month"))
    wanted = [0, monthly, *segment]
    assert any(menu[i]["label"].startswith("Share of ") for i in segment), menu
    other = [
        *answers[:-1],
        {**answers[-1], "picked": wanted, "labels": [menu[i]["label"] for i in wanted]},
    ]
    shown = ok("/dashboards/discover", {"database": "satis", "answers": other})["profile"]
    body = {"database": "satis", "answers": other, "digest": shown["digest"], "name": "Segment"}
    second = {"name": ok("/dashboards/certify", body)["name"], "database": "satis"}
    if ok("/dashboards/status", second)["published"]:
        assert ok("/dashboards/unpublish", second) == {"removed": True}
    beside = ok("/dashboards/publish", second)
    assert beside["created"] is True and beside["url"] != report["url"], beside
    assert beside["charts"] == len(wanted) and beside["figures"]["total_1"] == figures["total_1"]
    assert not ok("/dashboards/status", which)["differences"]

    # Changed: its answers are given again, the menu says what it shows, one chart goes.
    step = ok(
        "/dashboards/discover", {"database": "satis", "answers": [], "change": second["name"]}
    )
    assert step["question"]["about"] == "menu", step["question"]
    assert step["shows"] == other[-1]["labels"], step["shows"]
    fewer = [*answers[:-1], {**other[-1], "picked": wanted[:-1], "labels": step["shows"][:-1]}]
    shown = ok("/dashboards/discover", {"database": "satis", "answers": fewer})["profile"]
    body |= {"answers": fewer, "digest": shown["digest"], "replaces": second["name"]}
    second = {"name": ok("/dashboards/certify", body)["name"], "database": "satis"}
    assert len(ok("/dashboards")["profiles"]) == 2
    changed = ok("/dashboards/publish", second)
    assert (changed["url"], changed["created"]) == (beside["url"], False), changed
    assert changed["charts"] == len(wanted) - 1, changed
    checks.append("its charts changed from the menu alone, and the same dashboard updated")
    assert ok("/dashboards/unpublish", second) == {"removed": True}
    ok(f"/dashboards/profiles/{second['name']}", {"_delete": True})
    checks.append(f"a second dashboard beside it, {len(wanted)} other charts, shares among them")

    assert ok("/dashboards/unpublish", which) == {"removed": True}
    status, _ = call(f"/api/v1/dashboard/{slug}", base=SUPERSET, headers=session)
    assert status == 404, status
    ok(f"/dashboards/profiles/{kept['name']}", {"_delete": True})
    assert ok("/dashboards")["profiles"] == []
    checks.append("unpublished (gone from Superset) and the profile forgotten")

    ok("/databases/satis", {"_delete": True})
    assert ok("/dashboards")["databases"] == []
    checks.append("satis removed from the console, and gone from Dashboards")

    for line in checks:
        print(f"ok  {line}")
    print(f"{len(checks)} checks passed")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as error:
        print(f"FAILED: {error}", file=sys.stderr)
        sys.exit(1)
