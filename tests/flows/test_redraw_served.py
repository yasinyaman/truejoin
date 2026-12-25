"""Saving where a flow is drawn: the service, ``PUT`` and ``DELETE …/flows/{name}/layout``.

The first routes of the flows that write. What the store keeps is in
``adapters/test_redraw_store.py``; the trial is ``docs/plans/flows/spike/redraw/``.
"""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import Served, load_world
from tests.flows.test_commands import Desk
from tests.flows.test_masking import AUTH, L_MONEY, Installation
from tests.flows.test_places_served import GATHERED, SUPPLY, certify
from tests.flows.test_routes import KEYS, Site
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.application.flows import service as made
from truejoin.application.flows.service import (
    FlowAlteredError,
    FlowBusyError,
    FlowMisfitError,
    FlowRefusedError,
    FlowUnknownError,
    FlowWithheldError,
)
from truejoin.application.settings import ApiKeyConfig, AuthConfig
from truejoin.ports.flow_store import FlowStoreError

NAME, LOOK, LAYOUT = "supply-chain", "/flows/supply-chain", "/flows/supply-chain/layout"
ADMIN = AuthConfig(
    enabled=True,
    api_keys=[
        *KEYS,
        ApiKeyConfig(key="k-admin", name="boss", permissions=["read", "admin"], roles=["dpo"]),
        ApiKeyConfig(key="k-only", name="only", permissions=["admin"]),
    ],
)
#: Below everything there is; and a number no other part of an answer or an event has.
FREE = (271.5, 9753.25)
MOVED = {"positions": {"stored": list(FREE)}, "place_positions": {"warehouse": [0, 8642.5]}}


def admin_site(folder: Path, **more: Any) -> Site:
    site = Site(folder, **{"auth": ADMIN, "least": 1, **more})
    asyncio.run(certify(site.served))
    return site


@pytest.fixture
def site(tmp_path: Path) -> Site:
    return admin_site(tmp_path)


def put(site: Site, body: Any = MOVED, path: str = LAYOUT, key: str | None = "k-admin") -> Any:
    sent = body if isinstance(body, str | bytes) else json.dumps(body)
    headers = {"Content-Type": "application/json", **({"X-API-Key": key} if key else {})}
    return site.client.put(path, content=sent, headers=headers)


def delete(site: Site, path: str = LAYOUT, key: str | None = "k-admin") -> Any:
    return site.client.delete(path, headers={"X-API-Key": key} if key else {})


def both(site: Site, path: str = LAYOUT, key: str | None = "k-admin") -> list[Any]:
    return [put(site, path=path, key=key), delete(site, path=path, key=key)]


def saved(site: Site) -> list[str]:
    return sorted(path.name for path in site.served.folder.glob("*.layout.json"))


# -- the service -----------------------------------------------------------------------


async def certified(folder: Path, world: str = "tedarik") -> Served:
    served = Served(folder, world, least=1)
    await served.flows.certify(gathered(served.world.flow, PLACES[world]), world, by="ayse")
    return served


async def redraw(served: Served, positions: Any = None, places: Any = None, **more: Any) -> Any:
    name = served.world.flow.name
    return await served.flows.redraw(name, served.world.name, positions or {}, places or {}, **more)


@pytest.mark.parametrize("world", list(PLACES))
async def test_what_is_saved_is_drawn_and_survives_a_new_certification(
    tmp_path: Path, world: str
) -> None:
    served = await certified(tmp_path, world)
    name, before = served.world.flow.name, served.flows.kept_as(served.world.flow.name)
    stage, place = before.flow.stands_in("stage")[1], before.flow.stands_in("place")[1]
    found = await redraw(served, {stage: FREE}, {place: FREE})
    layout = found.stored.flow.layout
    assert layout.positions == {**before.flow.layout.positions, stage: FREE}
    assert layout.place_positions == {**before.flow.layout.place_positions, place: FREE}
    looked = await served.flows.look(name, world)
    assert found == looked and found.match == "exact"

    another = changed(gathered(served.world.flow, PLACES[world]), late=[])
    await served.flows.certify(another, world, by="bora")
    kept = served.flows.kept_as(name)
    assert kept.flow.digest == another.digest != before.flow.digest
    assert kept.flow.layout == layout
    # In the certified file now, and nowhere else: taken back, it is drawn as certified last.
    assert [path.suffix for path in served.folder.iterdir()] == [".yaml"]
    assert (await served.flows.drawn_as_certified(name, world)).stored.flow.layout == layout


async def test_a_saved_position_gives_way_to_the_one_a_file_brings(tmp_path: Path) -> None:
    served = await certified(tmp_path)
    await redraw(served, {"stored": FREE})
    file = GATHERED.model_copy(
        update={"layout": GATHERED.layout.model_copy(update={"positions": {"stored": (7, 700)}})}
    )
    await certify(served, file)
    assert served.flows.kept_as(NAME).flow.layout.positions["stored"] == (7, 700)


async def test_taken_back_it_is_drawn_as_it_was_certified(tmp_path: Path) -> None:
    served = await certified(tmp_path)
    before = await served.flows.look(NAME, "tedarik")
    await redraw(served, {"stored": FREE}, {"warehouse": FREE})
    assert await served.flows.drawn_as_certified(NAME, "tedarik") == before
    assert await served.flows.drawn_as_certified(NAME, "tedarik") == before  # nothing was saved


async def test_what_cannot_be_drawn_is_refused_and_nothing_is_saved(tmp_path: Path) -> None:
    served = await certified(tmp_path)
    layout = served.flows.kept_as(NAME).flow.layout
    at, places = layout.positions, layout.place_positions
    x, y = at["approved"]
    refused: list[tuple[Any, Any, str]] = [
        ({}, {}, "Nothing is said"),
        ({"nowhere": FREE}, {}, "'nowhere' is no stage"),
        ({"vendor": FREE}, {}, "'vendor' is no stage"),
        ({}, {"stored": FREE}, "'stored' is no place"),
        ({}, {"nowhere": FREE}, "'nowhere' is no place"),
        ({"stored": (float("nan"), 0)}, {}, "finite"),
        ({"stored": (0, float("inf"))}, {}, "finite"),
        ({}, {"vendor": (float("-inf"), 0)}, "finite"),
        ({"stored": (100_000.5, 0)}, {}, "100000"),
        ({"stored": (0, -100_001)}, {}, "100000"),
        # Over a stage that is not said; over a place; two said over each other.
        ({"stored": (x + 239, y + 119)}, {}, "'stored' would lie over 'approved'"),
        ({}, {"vendor": places["factory"]}, "'vendor' would lie over 'factory'"),
        ({"stored": FREE, "received": FREE}, {}, "would lie over"),
        ({f"s{n}": (0, 240 * n) for n in range(8)}, {}, "more stages"),
        ({}, {f"p{n}": (0, 240 * n) for n in range(6)}, "more places"),
    ]
    for positions, place_positions, words in refused:
        with pytest.raises(made.FlowDrawingError, match=words):
            await redraw(served, positions, place_positions)
    assert [path.suffix for path in served.folder.iterdir()] == [".yaml"]
    # The farthest there is, and a cell that only touches another's.
    await redraw(served, {"stored": (-100_000, 100_000)})
    await redraw(served, {"stored": (x, y + 120)})


async def test_two_that_change_cells_are_accepted(tmp_path: Path) -> None:
    served = await certified(tmp_path)
    at = served.flows.kept_as(NAME).flow.layout.positions
    found = await redraw(served, {"stored": at["approved"], "approved": at["stored"]})
    assert found.stored.flow.layout.positions["stored"] == at["approved"]
    # Judged by where things stand now, with what was saved before.
    with pytest.raises(FlowRefusedError, match="'received' would lie over 'approved'"):
        await redraw(served, {"received": at["stored"]})


async def test_what_lay_over_another_before_is_not_this_calls(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik", least=1)
    over = {"received": (0, 960), "stored": (0, 960)}
    await certify(
        served,
        GATHERED.model_copy(
            update={"layout": GATHERED.layout.model_copy(update={"positions": over})}
        ),
    )
    found = await redraw(served, {"approved": FREE})
    assert found.stored.flow.layout.positions["stored"] == (0, 960)
    with pytest.raises(FlowRefusedError, match="'stored' would lie over 'received'"):
        await redraw(served, {"stored": (0, 970)})


class Gate(asyncio.Semaphore):
    """The turn of a look, taken by nobody before ``count`` stand at it: each has judged what
    it was asked by then, and none has saved. One at a time from there on."""

    def __init__(self, count: int) -> None:
        super().__init__(1)
        self.count, self.all_here = count, asyncio.Event()

    async def acquire(self) -> Any:
        self.count -= 1
        if self.count <= 0:
            self.all_here.set()
        await self.all_here.wait()
        return await super().acquire()


async def test_of_two_at_once_the_second_is_refused_the_cell_of_the_first(tmp_path: Path) -> None:
    served = await certified(tmp_path)
    object.__setattr__(served.flows, "looks", Gate(2))
    stages = ("approved", "received")  # whichever of them comes first
    said = await asyncio.gather(
        *(redraw(served, {stage: FREE}) for stage in stages), return_exceptions=True
    )
    refused = [one for one in said if isinstance(one, made.FlowDrawingError)]
    assert len(refused) == 1, said
    second = said.index(refused[0])
    first = said[1 - second]
    assert first.stored.flow.layout.positions[stages[1 - second]] == FREE
    with pytest.raises(made.FlowDrawingError) as later:
        await redraw(served, {stages[second]: FREE})
    assert str(refused[0]) == str(later.value)
    assert (await served.flows.look(NAME, "tedarik")).stored == first.stored


async def test_two_at_once_that_are_in_no_ones_way_are_both_saved(tmp_path: Path) -> None:
    served = await certified(tmp_path)
    object.__setattr__(served.flows, "looks", Gate(2))
    await asyncio.gather(redraw(served, {"approved": FREE}), redraw(served, {}, {"vendor": FREE}))
    layout = served.flows.kept_as(NAME).flow.layout
    assert layout.positions["approved"] == layout.place_positions["vendor"] == FREE


async def test_a_flow_that_says_no_place_takes_no_place_position(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served, SUPPLY.flow)
    for name in ("stored", "warehouse"):
        with pytest.raises(FlowRefusedError, match="says no place"):
            await redraw(served, {}, {name: FREE})


async def test_it_goes_through_the_door_a_look_uses(tmp_path: Path) -> None:
    served = await certified(tmp_path)
    flows, move = served.flows, {"stored": FREE}

    def asked(name: str = NAME, **more: Any) -> list[Any]:
        return [
            flows.redraw(name, "tedarik", move, {}, **more),
            flows.drawn_as_certified(name, "tedarik", **more),
        ]

    async def refused(error: type[Exception], asking: list[Any]) -> None:
        for one in asking:
            with pytest.raises(error):
                await one

    await refused(FlowUnknownError, asked("nope"))
    await refused(FlowWithheldError, asked(may_read=lambda reads: "amount_total" not in str(reads)))
    object.__setattr__(flows, "wait_seconds", 0.01)
    object.__setattr__(flows, "looks", asyncio.Semaphore(0))
    await refused(FlowBusyError, asked())
    object.__setattr__(flows, "looks", asyncio.Semaphore(1))
    served.factory.since["purchase_order", "amount_total"] = "VARCHAR"
    await refused(FlowMisfitError, asked())
    served.factory.since.clear()
    (file,) = served.folder.iterdir()
    file.write_text(file.read_text().replace("state <> 'cancel'", "state = 'done'"))
    await refused(FlowAlteredError, asked())
    assert list(served.folder.iterdir()) == [file]


async def test_the_files_are_written_off_the_servers_loop(tmp_path: Path, monkeypatch) -> None:
    served = await certified(tmp_path)
    store, seen = type(served.flows.store), []
    for name in ("redraw", "as_certified"):
        does = getattr(store, name)

        def seen_in(self: Any, *args: Any, does: Any = does) -> Any:
            seen.append(threading.get_ident())
            return does(self, *args)

        monkeypatch.setattr(store, name, seen_in)
    await redraw(served, {"stored": FREE})
    await served.flows.drawn_as_certified(NAME, "tedarik")
    assert len(seen) == 2 and threading.get_ident() not in seen


async def test_a_flow_certified_anew_meanwhile_is_told_from_a_folder_that_is_full(
    tmp_path: Path, monkeypatch
) -> None:
    served = await certified(tmp_path)
    store = type(served.flows.store)
    does, loop = store.redraw, asyncio.get_running_loop()

    def replaced(self: Any, *args: Any) -> Any:
        again = served.flows.certify(changed(GATHERED, late=[]), "tedarik", by="bora")
        asyncio.run_coroutine_threadsafe(again, loop).result(30)
        return does(self, *args)

    monkeypatch.setattr(store, "redraw", replaced)
    with pytest.raises(made.FlowReplacedError, match="certified anew"):
        await redraw(served, {"stored": FREE})
    assert [path.suffix for path in served.folder.iterdir()] == [".yaml"]

    def full(self: Any, *args: Any) -> Any:
        raise FlowStoreError("the positions could not be written: No space left on device")

    monkeypatch.setattr(store, "redraw", full)
    with pytest.raises(made.FlowUnsavedError, match="No space left"):
        await redraw(served, {"stored": FREE})


# -- the routes: who -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "status", "words"),
    [
        (None, 401, ""),
        ("nope", 401, ""),
        ("k-asker", 403, "'read' required"),
        ("k-only", 403, "'read' required"),
        ("k-reader", 403, "'admin' required"),
        ("k-ruled", 403, "row rules"),
        ("k-elsewhere", 403, "row rules"),
    ],
)
def test_who_may_not_draw(site: Site, key: str | None, status: int, words: str) -> None:
    for said in both(site, key=key):
        assert said.status_code == status and words in said.text
    assert saved(site) == []
    # As on every route: a permission that is missing leaves no event, row rules one each.
    events = [event for event in site.served.events() if event["event"] != "sign_in"]
    assert [(e["action"], e["status"], e["flow"]) for e in events] == (
        [("update", 403, NAME)] * 2 if "row rules" in words else []
    )


def test_a_caller_with_masks_draws_only_the_flows_they_may_read(tmp_path: Path) -> None:
    keys = [*AUTH["api_keys"], {"key": "k-m", "name": "m", "permissions": ["read", "admin"]}]
    here = Installation(tmp_path, L_MONEY)
    here.served.settings.settings.auth = AuthConfig(enabled=True, api_keys=keys)
    as_m, path = {"X-API-Key": "k-m"}, "/api/v1/flows/{}/layout"
    with here.running() as client:
        body = {"positions": {"stored": list(FREE)}}
        for refused in (
            client.put(path.format("supply-chain"), json=body, headers=as_m),
            client.delete(path.format("supply-chain"), headers=as_m),
        ):
            assert refused.status_code == 403 and "masked" in refused.text
            assert "amount" not in refused.text
        plain = client.put(path.format("supply-plain"), json=body, headers=as_m)
        assert plain.status_code == 200, plain.text
        assert plain.json()["positions"]["stored"] == list(FREE)
        assert client.delete(path.format("supply-plain"), headers=as_m).status_code == 200
    assert [(e["action"], e["status"], e["flow"]) for e in here.served.events()] == [
        ("update", 403, "supply-chain"),
        ("update", 403, "supply-chain"),
        ("update", 200, "supply-plain"),
        ("update", 200, "supply-plain"),
    ]


def test_a_masked_caller_is_refused_where_nothing_is_labelled(tmp_path: Path) -> None:
    masking = {"enabled": True, "rules": {"email": "redact"}, "exempt_roles": ["dpo"]}
    keys = [ApiKeyConfig(key="k-m", name="m", permissions=["read", "admin"]), *ADMIN.api_keys]
    site = admin_site(tmp_path, masking=masking, auth=AuthConfig(enabled=True, api_keys=keys))
    assert [said.status_code for said in both(site, key="k-m")] == [403, 403]
    assert [said.status_code for said in both(site)] == [200, 200]
    assert [e["status"] for e in site.served.events()] == [403, 403, 200, 200]


def test_without_authentication_it_is_drawn_in_development_only(tmp_path: Path) -> None:
    for auth in (None, AuthConfig(enabled=False)):
        for said in both(admin_site(tmp_path / "p", auth=auth, env="production"), key=None):
            assert said.status_code == 409 and "Authentication is off" in said.text
        for said in both(admin_site(tmp_path / "d", auth=auth, env="development"), key=None):
            assert said.status_code == 200


def test_a_path_made_public_is_drawn_by_nobody_in_particular(tmp_path: Path) -> None:
    auth = AuthConfig(enabled=True, api_keys=ADMIN.api_keys, public_paths=["/flows"])
    site = admin_site(tmp_path, auth=auth)
    assert [said.status_code for said in both(site, key=None)] == [403, 403]


# -- the routes: what ------------------------------------------------------------------


def test_a_drawing_is_answered_as_a_look_is_and_figures_stay(site: Site) -> None:
    before, figures = site.get(LOOK).json(), site.get(f"{LOOK}/metrics").text
    said = put(site)
    assert said.status_code == 200 and said.json() == site.get(LOOK).json()
    assert said.json() == {
        **before,
        "positions": {**before["positions"], "stored": list(FREE)},
        "place_positions": {**before["place_positions"], "warehouse": [0, 8642.5]},
    }
    assert site.get(f"{LOOK}/metrics").text == figures
    assert len(saved(site)) == 1
    back = delete(site)
    assert back.status_code == 200 and back.json() == before == site.get(LOOK).json()
    assert saved(site) == []


def test_either_part_may_be_left_out(site: Site) -> None:
    assert put(site, {"positions": MOVED["positions"]}).status_code == 200
    said = put(site, {"place_positions": MOVED["place_positions"]})
    assert said.status_code == 200 and said.json()["positions"]["stored"] == list(FREE)


BAD = {
    "nothing": {},
    "both empty": {"positions": {}, "place_positions": {}},
    "a key there is none of": {**MOVED, "icons": {}},
    "three numbers": {"positions": {"stored": [0, 9000, 1]}},
    "one number": {"positions": {"stored": [0]}},
    "a string": {"positions": {"stored": ["0", 9000]}},
    "a truth": {"positions": {"stored": [True, 9000]}},
    "null": {"positions": None},
    "a list": [MOVED],
    "NaN": '{"positions": {"stored": [NaN, 0]}}',
    "Infinity": '{"positions": {"stored": [0, Infinity]}}',
    "past what a float holds": '{"positions": {"stored": [0, -1e999]}}',
    "too far": {"positions": {"stored": [0, 100_001]}},
    "an unknown name": {"positions": {"stored": [0, 9000], "nowhere-9753": [0, 0]}},
    "a place there is none of": {"place_positions": {"nowhere-9753": [0, 0]}},
    "more than the flow has": {"positions": {f"nowhere-{n}": [0, 0] for n in range(20)}},
    "more than any flow": {"positions": {f"nowhere-{n}": [0, 0] for n in range(1500)}},
    "past 64 kB": '{"positions": {"stored": [0, 9000]}' + " " * 70_000 + "}",
    "no JSON": "{nowhere",
    "no text": b"\xff\xfe\x00",
    "no body": "",
    "too deep": "[" * 60_000,
}


def test_each_bad_body_is_refused_recorded_and_saves_nothing(site: Site) -> None:
    for number, (what, body) in enumerate(BAD.items(), start=1):
        said = put(site, body)
        assert said.status_code == 422, (what, said.status_code, said.text)
        assert isinstance(said.json()["detail"], str) and len(said.text) < 500, what
        events = site.served.events()
        assert len(events) == number, what
        assert (events[-1]["action"], events[-1]["status"]) == ("update", 422)
        assert (events[-1]["flow"], events[-1]["change"]) == (NAME, "")
    assert saved(site) == [] and "nowhere" not in site.served.trail.read_text()


def test_a_body_is_not_looked_at_for_somebody_who_may_not_draw(site: Site) -> None:
    for key, status in ((None, 401), ("k-reader", 403), ("k-ruled", 403)):
        assert put(site, "{nowhere", key=key).status_code == status


def test_each_refusal_has_the_status_a_look_has(site: Site) -> None:
    statuses = []

    def refused(status: int, path: str = LAYOUT) -> None:
        for said in both(site, path=path):
            assert said.status_code == status, said.text
            statuses.append(status)

    refused(404, "/flows/nope/layout")
    refused(404, f"{LAYOUT}?database=nope")
    site.served.factory.since["purchase_order", "amount_total"] = "VARCHAR"
    refused(409)
    site.served.factory.since.clear()
    site.served.factory.stalled = {"get_tables"}
    object.__setattr__(site.served.flows, "query_seconds", 0.05)
    refused(502)
    site.served.factory.stalled = set()
    object.__setattr__(site.served.flows, "query_seconds", 30)
    object.__setattr__(site.served.flows, "wait_seconds", 0.01)
    for ask in (put, delete):  # a fresh one each time: a request is a loop of its own here
        object.__setattr__(site.served.flows, "looks", asyncio.Semaphore(0))
        busy = ask(site)
        assert busy.status_code == 429 and busy.headers["Retry-After"]
        statuses.append(429)
    object.__setattr__(site.served.flows, "looks", asyncio.Semaphore(1))
    for file in site.served.folder.glob("*purchase-order*.yaml"):
        file.write_text(file.read_text().replace("state <> 'cancel'", "state = 'done'"))
    refused(409)
    assert [event["status"] for event in site.served.events()] == statuses
    assert {event["action"] for event in site.served.events()} == {"update"}
    assert saved(site) == []


def test_two_databases_have_to_be_told_apart(tmp_path: Path) -> None:
    auth = AuthConfig(enabled=True, api_keys=ADMIN.api_keys)
    two = Site(tmp_path, "tedarik", "musteri", auth=auth, least=1)
    assert [said.status_code for said in both(two)] == [422, 422]
    assert delete(two, f"{LAYOUT}?database=tedarik").status_code == 200
    # Certified on the other database, which is of another engine.
    assert delete(two, f"{LAYOUT}?database=musteri").status_code == 409
    assert [e["database"] for e in two.served.events()] == ["", "", "tedarik", "musteri"]


def test_a_folder_that_cannot_be_written_is_the_servers_fault(site: Site, monkeypatch) -> None:
    def full(self: Any, *args: Any) -> Any:
        raise FlowStoreError("the positions could not be written: No space left on device")

    monkeypatch.setattr(type(site.served.flows.store), "redraw", full)
    said = put(site)
    assert said.status_code == 500 and "No space left" in said.json()["detail"]
    (event,) = site.served.events()
    assert (event["action"], event["status"], event["change"]) == ("update", 500, "")


@pytest.mark.parametrize("name", ["%2E%2E", "..%2Fsecret", "a%0Aforged", "x" * 200, "%00"])
def test_a_name_that_is_no_address_is_answered_as_a_look_is_and_becomes_no_path(
    site: Site, name: str
) -> None:
    before = sorted(site.served.folder.parent.rglob("*"))
    looked = site.get(f"/flows/{name}").status_code
    assert looked == 404
    for said in both(site, path=f"/flows/{name}/layout"):
        assert said.status_code == looked
    after = sorted(site.served.folder.parent.rglob("*"))
    assert [path for path in after if path != site.served.trail] == before
    assert all(event.get("flow", "") == "" for event in site.served.events())


async def hung_up(app: Any, path: str = LAYOUT) -> list[Any]:
    """What ``app`` sends to a PUT whose caller goes away after one byte of its body."""
    coming = [
        {"type": "http.request", "body": b"{", "more_body": True},
        {"type": "http.disconnect"},
    ]
    sent: list[Any] = []

    async def receive() -> Any:
        return coming.pop(0) if len(coming) > 1 else coming[0]

    async def send(message: Any) -> None:
        sent.append(message)

    headers = [(b"x-api-key", b"k-admin"), (b"content-length", b"1000")]
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "PUT"}
    where = {"path": path, "raw_path": path.encode(), "query_string": b"", "root_path": ""}
    ends = {"scheme": "http", "client": ("127.0.0.1", 1), "server": ("site", 80)}
    await app({**scope, **where, **ends, "headers": headers, "state": {}}, receive, send)
    return sent


def test_a_caller_who_goes_away_is_one_event_and_no_failure(site: Site) -> None:
    asyncio.run(hung_up(site.client.app))
    (event,) = site.served.events()
    assert (event["action"], event["status"]) == ("update", 400)
    assert (event["flow"], event["database"], event["change"]) == (NAME, "tedarik", "")
    assert saved(site) == []


def test_a_caller_who_goes_away_leaves_no_traceback_in_the_servers_log(
    tmp_path: Path, caplog
) -> None:
    keys = [{"key": "k-admin", "name": "boss", "permissions": ["read", "admin"], "roles": ["dpo"]}]
    here = Installation(tmp_path, L_MONEY)
    here.served.settings.settings.auth = AuthConfig(enabled=True, api_keys=keys)
    with here.running() as client:
        assert client.portal is not None
        client.portal.call(hung_up, client.app, f"/api/v1{LAYOUT}")
    assert [(e["action"], e["status"]) for e in here.served.events()] == [("update", 400)]
    assert [r for r in caplog.records if r.exc_info or r.levelname == "ERROR"] == []


@pytest.mark.parametrize("length", [64, 5000])
def test_a_database_name_that_is_too_long_is_refused_and_recorded(site: Site, length: int) -> None:
    long = "x" * length
    refused = both(site, path=f"{LAYOUT}?database={long}")
    events = site.served.events()
    assert [(e["action"], e["status"], e["flow"], e["database"]) for e in events] == [
        ("update", 422, NAME, "")
    ] * 2
    assert "xxxx" not in site.served.trail.read_text() and saved(site) == []
    for said in refused:
        assert said.status_code == 422 and "63" in said.json()["detail"]
        assert long not in said.text
    # One that is as long as a name may be is only one there is none of.
    assert put(site, path=f"{LAYOUT}?database={'x' * 63}").status_code == 404
    # What reads answers as it did, and leaves nothing.
    count = len(site.served.events())
    assert site.get(LOOK, database=long).status_code == 422
    assert len(site.served.events()) == count


def test_the_length_of_a_database_name_is_still_described(site: Site) -> None:
    paths = site.client.get("/openapi.json").json()["paths"]
    looked, put_, deleted = (
        next(p for p in paths[path][how]["parameters"] if p["name"] == "database")
        for path, how in (
            ("/flows/{name}", "get"),
            ("/flows/{name}/layout", "put"),
            ("/flows/{name}/layout", "delete"),
        )
    )
    assert put_ == deleted and "63" in json.dumps(put_) and "63" in json.dumps(looked)


async def test_of_two_puts_at_once_the_second_is_refused_and_recorded(tmp_path: Path) -> None:
    site = await asyncio.to_thread(admin_site, tmp_path)
    object.__setattr__(site.served.flows, "looks", Gate(2))
    through = httpx.ASGITransport(app=site.client.app)
    async with httpx.AsyncClient(transport=through, base_url="http://site") as client:

        async def ask(stage: str) -> httpx.Response:
            body = {"positions": {stage: list(FREE)}}
            return await client.put(LAYOUT, json=body, headers={"X-API-Key": "k-admin"})

        stages = ("approved", "received")  # whichever of them comes first
        said = await asyncio.gather(*map(ask, stages))
        assert sorted(one.status_code for one in said) == [200, 422], [one.text for one in said]
        last = [one.status_code for one in said].index(422)
        second, later = said[last], await ask(stages[last])
    assert (second.status_code, second.json()) == (later.status_code, later.json())
    words = f"'{stages[last]}' would lie over '{stages[1 - last]}'"
    assert words in second.json()["detail"]
    assert "271.5" not in second.text and "9753" not in second.text
    events = [(e["action"], e["status"], e["flow"], e["change"]) for e in site.served.events()]
    drawn = ("update", 200, NAME, f"flow layout {GATHERED.digest}: 1 position")
    assert events == [drawn, *[("update", 422, NAME, "")] * 2]
    trail = site.served.trail.read_text()
    assert "271.5" not in trail and "9753" not in trail and "received" not in trail


# -- the trail -------------------------------------------------------------------------


def test_each_drawing_is_one_event_of_names_and_a_count(site: Site) -> None:
    three = {"positions": {"stored": [0, 9753], "received": [0, 8642]}, "place_positions": {}}
    assert put(site).status_code == put(site, three).status_code == 200
    assert put(site, {"positions": {"stored": [0, 7531]}}).status_code == 200
    assert delete(site).status_code == delete(site).status_code == 200
    events, digest = site.served.events(), GATHERED.digest
    assert [event["change"] for event in events] == [
        f"flow layout {digest}: 2 positions",
        f"flow layout {digest}: 2 positions",
        f"flow layout {digest}: 1 position",
        f"flow layout {digest}: as certified",
        f"flow layout {digest}: as certified",
    ]
    for event in events:
        assert (event["event"], event["action"]) == ("catalog_change", "update")
        assert (event["status"], event["is_write"]) == (200, True)
        assert (event["actor"], event["roles"]) == ("boss", ["dpo"])
        assert (event["database"], event["flow"]) == ("tedarik", NAME)
        assert event["table"] == ",".join(GATHERED.tables)
    trail = site.served.trail.read_text()
    for never in ("271.5", "9753", "8642", "7531", "stored", "warehouse", "positions\\"):
        assert never not in trail, never


# -- what the interface and the command say --------------------------------------------


def test_the_body_is_described(site: Site) -> None:
    path = site.client.get("/openapi.json").json()["paths"]["/flows/{name}/layout"]
    body = path["put"]["requestBody"]["content"]["application/json"]["schema"]
    assert set(body["properties"]) == {"positions", "place_positions"}
    assert body["additionalProperties"] is False
    assert "admin" in path["put"]["description"] and "requestBody" not in path["delete"]


def test_show_prints_where_things_are_drawn_now(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    assert desk.on("certify", "--by", "ayse").exit_code == 0
    asyncio.run(desk.served.flows.redraw(NAME, "tedarik", {"stored": FREE}, {}))
    shown = read_flow(desk.run("show", NAME).output)
    assert shown.layout.positions["stored"] == FREE
    assert shown.digest == load_world("tedarik").flow.digest
