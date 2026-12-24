"""The Flows screen in a real browser while what it shows changes under it.

The flow is certified anew through the product while its page is open: whatever is read next
answers with another definition's digest, and is never drawn under the old one's name. Then a
stage called as something every JavaScript object has, figures all held back, a box's
lateness in both languages, and addresses that name nothing.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from bench.discovery.worlds import Speaking
from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.browser import Browser, required_chrome
from tests.flows.serving import ADMIN, DRAWN, bring_to_today, config_of, served, signed_in
from tests.flows.support import aimed, load_world
from truejoin.application.settings import DatabaseConfig, Settings
from truejoin.bootstrap import build_container
from truejoin.domain.flows.flow import Flow

pytestmark = pytest.mark.integration

WORLD = load_world("tedarik")
#: Without a goal, so that the place view alone is read until a place of several stages is picked.
PLAIN = gathered(WORLD.flow, PLACES["tedarik"])
FLOW = aimed(WORLD, PLAIN)
NAME = FLOW.name


def told(flow: Flow, **changes: Any) -> Flow:
    return changed(flow, **changes)


def only_dear(flow: Flow) -> Flow:
    """The same stages, of fewer orders."""
    counts = flow.model_dump(by_alias=True)["objects"]["order"]["counts"]
    return told(
        flow,
        objects__order__counts=[*counts, {"expr": "amount_total > 1000", "evidence": "human"}],
    )


def without(flow: Flow, stage: str) -> Flow:
    stages = flow.model_dump(by_alias=True)["stages"]
    return told(flow, stages=[one for one in stages if one["id"] != stage])


def renamed(flow: Flow, stage: str, name: str) -> Flow:
    stages = flow.model_dump(by_alias=True)["stages"]
    return told(flow, stages=[{**s, "id": name} if s["id"] == stage else s for s in stages])


#: What the page shows, and what it holds back from the keyboard and the mouse.
SEEN = """(() => {
  const text = (one) => document.querySelector(one)?.textContent ?? null;
  return {
    digest: text('.flow-facts code'),
    status: text('#flows-status'),
    notice: text('.flow-notice'),
    boxes: Object.fromEntries([...document.querySelectorAll('.flow-place')].map(
      (g) => [g.dataset.place, g.querySelector('.flow-stock').textContent])),
    picked: document.querySelector('.flow-place.on')?.dataset.place,
    view: document.querySelector('[name="flow-view"]:checked')?.value,
    unit: document.querySelector('[name="flow-unit"]:checked')?.value,
    dates: [...document.querySelectorAll('.flow-window input')].map((one) => one.value),
    inert: [...document.querySelectorAll('[inert]')].map((one) => one.id || one.className),
    arranging: !!document.querySelector('.flow-canvas.arranging'),
    hash: location.hash,
  };
})()"""
#: Runs before the page's own scripts: `window.answer(url, body)` may write an answer otherwise,
#: `window.wait(url)` hold one back; `drawn` keeps every pair of digest and boxes there was.
BETWEEN = """
(() => {
  const real = window.fetch;
  window.asked = [];
  window.waiting = 0; // how many are asked and not answered
  window.fetch = (...all) => {
    window.waiting++;
    return ask(...all).finally(() => window.waiting--);
  };
  const ask = async (url, ...rest) => {
    window.asked.push(String(url));
    await window.wait?.(String(url));
    const got = await real(url, ...rest);
    if (!window.answer || !got.ok || !String(url).includes('/flows/')) return got;
    const body = await got.json();
    return new Response(JSON.stringify(window.answer(String(url), body) ?? body), got);
  };
  window.drawn = new Set();
  new MutationObserver(() => {
    const code = document.querySelector('.flow-facts code');
    const boxes = [...document.querySelectorAll('.flow-stock')].map((one) => one.textContent);
    if (code && boxes.length) window.drawn.add(`${code.textContent} ${boxes.join(' ')}`);
  }).observe(document, { subtree: true, childList: true });
})();
"""
PRESS = """((label) => [...document.querySelectorAll('#flows-body cds-button, cds-modal cds-button')]
  .find((one) => one.textContent.trim() === label).click())"""


class Page:
    """The screen on one flow, as somebody has it open."""

    def __init__(self, browser: Browser, site: str) -> None:
        self.browser, self.site, self.opened = browser, site, 0

    def open(self, hash_: str, until: str = DRAWN) -> None:
        self.opened += 1  # another address than the last, or nothing is loaded again
        self.browser.call("Page.navigate", url=f"{self.site}/ui?{self.opened}{hash_}")
        self.browser.until(until)
        self.settle()

    def settle(self) -> None:
        """Until nothing was asked of the server for a while: what follows a drawing is there."""
        self.browser.read(
            "new Promise((done) => { let n = -1; const look = () => { const now = "
            "performance.getEntriesByType('resource').length + window.asked.length; "
            "if (now === n && !window.waiting && !document.querySelector('[aria-busy]')) done(); "
            "else { n = now; setTimeout(look, 600); } }; look(); })"
        )

    def press(self, label: str) -> None:
        self.browser.read(f"{PRESS}({json.dumps(label)})")

    def click(self, one: str) -> None:
        self.browser.read(
            f"document.querySelector({json.dumps(one)})"
            ".dispatchEvent(new MouseEvent('click', { bubbles: true }))"
        )

    def switch(self, name: str, value: str) -> None:
        self.browser.read(f'document.querySelector(\'[name="{name}"][value="{value}"]\').click()')

    def key(self, place: str, key: str) -> None:
        self.browser.read(
            f"document.querySelector('[data-place=\"{place}\"]').dispatchEvent("
            f"new KeyboardEvent('keydown', {{ key: '{key}', bubbles: true, cancelable: true }}))"
        )

    def set_day(self, day: str, which: str = "first") -> None:
        self.browser.read(
            f"(() => {{ const one = document.querySelector('.flow-window input:{which}-of-type'); one.focus();"
            f"one.value = '{day}'; one.dispatchEvent(new Event('change')); }})()"
        )
        self.browser.read("new Promise((done) => setTimeout(done, 500))")

    def seen(self) -> dict[str, Any]:
        return self.browser.read(SEEN)


@dataclass
class Product:
    """The product on the world, and a way to certify that a thread may take."""

    site: str
    prefix: str
    database: str
    certify: Callable[[Flow], str]

    def get(self, path: str) -> dict[str, Any]:
        address = path if path.startswith("http") else f"{self.site}{self.prefix}/flows/{path}"
        with httpx.Client(headers={"X-API-Key": ADMIN}, trust_env=False) as routes:
            return routes.get(address).raise_for_status().json()

    @contextmanager
    def page(self, program: str, *first: str, wide: int = 1336) -> Iterator[Page]:
        with Browser(program) as browser:
            size = {"width": wide, "height": 960, "deviceScaleFactor": 1, "mobile": False}
            browser.call("Emulation.setDeviceMetricsOverride", **size)
            for source in (signed_in(ADMIN), BETWEEN, *first):
                browser.call("Page.addScriptToEvaluateOnNewDocument", source=source)
            yield Page(browser, self.site)
            browser.read("1")  # what was thrown until now is read with it
            assert browser.thrown == []
            assert browser.read("window.violations") == []


@asynccontextmanager
async def product(
    postgres: DatabaseConfig, gateway: Any, folder: Path, least: int = 1
) -> AsyncIterator[Callable[[Callable[[Product], None]], Any]]:
    """What runs a test in a thread, with the product served beside it."""
    settings = Settings.model_validate(config := config_of(postgres, folder, least))
    flows, loop = build_container(settings).flows, asyncio.get_running_loop()
    checks = frozenset({"order_holds", "small_groups"})

    def certify(flow: Flow) -> str:
        """The digest it is certified under."""
        asked = flows.certify(flow, postgres.name, by="ayse", accepted=checks)
        return asyncio.run_coroutine_threadsafe(asked, loop).result(60).stored.flow.digest

    def serve(test: Callable[[Product], None]) -> None:
        with served(folder, config) as site:
            test(Product(site, settings.settings.api_prefix, postgres.name, certify))

    database = Speaking(gateway)
    await database.hold(WORLD)
    try:
        await bring_to_today(gateway, WORLD, postgres.options.get("schema", "public"))
        yield lambda test: asyncio.to_thread(serve, test)
    finally:
        await database.forget(WORLD)


@pytest.fixture(scope="module")
def program() -> str:
    return required_chrome()


ANEW = "This flow was certified anew while it was open: it is shown as it is now."


def holds_together(on: Product, page: Page, digest: str, before: Mapping[str, Any]) -> None:
    """The page shows the flow of ``digest`` and its figures, says so, and never mixed two."""
    page.browser.until(f"({SEEN}).digest === '{digest}' && {DRAWN}")
    page.settle()
    seen = page.seen()
    assert seen["status"] == ANEW
    assert seen["inert"] == [] and not seen["arranging"]
    asked = page.browser.read("window.asked")
    shown = [one for one in asked if "/metrics?" in one and f"by={seen['view']}" in one][-1]
    figures = on.get(f"{on.site}{shown}")
    assert figures["digest"] == digest
    assert seen["boxes"] == {name: str(one["value"]) for name, one in figures["stock"].items()}
    old = {
        one for one in page.browser.read("[...window.drawn]") if one.startswith(before["digest"])
    }
    assert old <= {" ".join([before["digest"], *before["boxes"].values()])}


async def test_a_flow_certified_anew_is_opened_again_whatever_is_read_next(
    program: str, postgres_config: DatabaseConfig, pg_gateway: Any, tmp_path: Path
) -> None:
    def test(on: Product) -> None:
        def turned(
            flow: Flow, act: Callable[[Page], None], at: str = "", to: Flow | None = None
        ) -> tuple[dict[str, Any], dict[str, Any]]:
            on.certify(flow)
            with on.page(program) as page:
                page.open(f"#flows/{NAME}{at}")
                before = page.seen()
                digest = on.certify(to or only_dear(flow))
                assert digest != before["digest"]
                act(page)
                holds_together(on, page, digest, before)
                return before, page.seen()

        # The window: with the dates that were asked for.
        before, seen = turned(FLOW, lambda page: page.set_day("2026-01-15"), "/factory")
        assert seen["dates"] == ["2026-01-15", before["dates"][1]]
        assert (seen["picked"], seen["hash"]) == ("factory", f"#flows/{NAME}/factory")
        # The unit, where the eight are all that is asked.
        _, seen = turned(FLOW, lambda page: page.switch("flow-unit", "months"), "/warehouse")
        assert (seen["unit"], seen["picked"]) == ("months", "warehouse")
        # The other view, and what of it stands for what was picked.
        _, seen = turned(PLAIN, lambda page: page.switch("flow-view", "stage"), "/customer")
        assert (seen["view"], seen["picked"]) == ("stage", "delivered")
        assert seen["hash"] == f"#flows/{NAME}/delivered"
        # One of the eight.
        turned(FLOW, lambda page: page.click(".flow-weeks button[data-week='3']"))
        # The stages of a place.
        _, seen = turned(PLAIN, lambda page: page.click("[data-place='vendor']"), "/customer")
        assert (seen["view"], seen["picked"]) == ("place", "vendor")
        # What was picked is gone, and so is its box.
        _, seen = turned(
            FLOW,
            lambda page: page.set_day("2026-01-15"),
            "/factory",
            without(FLOW, "produced"),
        )
        assert (seen["picked"], seen["hash"]) == ("vendor", f"#flows/{NAME}/vendor")
        assert "factory" not in seen["boxes"]
        # A box more.
        fewer = without(PLAIN, "produced")
        turned(fewer, lambda page: page.switch("flow-view", "stage"), "/customer", PLAIN)

    async with product(postgres_config, pg_gateway, tmp_path) as run:
        await run(test)


async def test_a_flow_that_became_one_of_todays_states_is_opened_again(
    program: str, postgres_config: DatabaseConfig, pg_gateway: Any, tmp_path: Path
) -> None:
    """Its history is refused, and a refusal carries no digest."""
    today = told(WORLD.following("workorder"), name=NAME)

    def test(on: Product) -> None:
        on.certify(FLOW)
        with on.page(program) as page:
            page.open(f"#flows/{NAME}")
            digest = on.certify(today)
            page.switch("flow-unit", "days")
            page.browser.until(f"({SEEN}).digest === '{digest}'")
            page.settle()
            seen = page.seen()
            assert seen["status"] == ANEW and set(seen["boxes"]) == {
                "waiting",
                "running",
                "finished",
            }

    async with product(postgres_config, pg_gateway, tmp_path) as run:
        await run(test)


async def test_figures_that_never_agree_with_the_flow_end_in_a_message(
    program: str, postgres_config: DatabaseConfig, pg_gateway: Any, tmp_path: Path
) -> None:
    """Which of the reads it is that disagrees makes no difference: not for ever, and never drawn."""

    def test(on: Product) -> None:
        on.certify(PLAIN)
        looks = f"window.asked.filter((one) => /flows.{NAME}[?]/.test(one)).length"
        with on.page(program) as page:
            for part in ("by=place&from", "/history", "by=stage&from"):
                page.open(f"#flows/{NAME}")
                before = page.browser.read(looks)
                page.browser.read(
                    "void (window.answer = (url, body) => "
                    f"url.includes('{part}') ? {{ ...body, digest: 'another' }} : body)"
                )
                page.set_day(str(date.today() - timedelta(days=1)), "last")
                page.browser.until(f"({SEEN}).notice?.includes('certified anew again and again')")
                page.settle()
                assert 1 <= page.browser.read(looks) - before <= 3, part
                assert page.seen()["boxes"] == {} and page.seen()["inert"] == []
                # And once they agree, by its own button.
                page.browser.read("void (window.answer = null)")
                page.press("Try again")
                page.browser.until(DRAWN)
                page.settle()
                assert page.seen()["status"] == ""

    async with product(postgres_config, pg_gateway, tmp_path) as run:
        await run(test)


async def test_what_was_arranged_is_saved_and_drawn_though_the_flow_was_certified_anew(
    program: str, postgres_config: DatabaseConfig, pg_gateway: Any, tmp_path: Path
) -> None:
    def test(on: Product) -> None:
        fewer = without(FLOW, "produced")
        row = "document.querySelector('[data-place=\"returned\"]').getAttribute('transform')"
        for was, now in ((fewer, FLOW), (FLOW, fewer)):
            on.certify(was)
            with on.page(program) as page:
                page.open(f"#flows/{NAME}/returned")
                before, first = page.seen(), page.browser.read(row)
                page.press("Arrange")
                page.key("returned", "ArrowDown")
                digest = on.certify(now)
                page.press("Save positions")
                holds_together(on, page, digest, before)
                assert page.seen()["picked"] == "returned"
                saved = on.get(NAME)["place_positions"]
                assert saved["returned"][1] > saved["warehouse"][1]
                across, down = page.browser.read(row)[10:-1].split(" ")
                assert float(down) > float(first[10:-1].split(" ")[1]), across
                # The mode can be gone into, and left, as before.
                page.press("Arrange")
                assert page.seen()["arranging"] and "flows-nav" in page.seen()["inert"]
                page.press("Cancel")
                assert not page.seen()["arranging"] and page.seen()["inert"] == []

    async with product(postgres_config, pg_gateway, tmp_path) as run:
        await run(test)


async def test_an_answer_that_comes_while_the_boxes_are_moved_waits_for_the_end_of_it(
    program: str, postgres_config: DatabaseConfig, pg_gateway: Any, tmp_path: Path
) -> None:
    def test(on: Product) -> None:
        on.certify(FLOW)
        with on.page(program) as page:
            page.open(f"#flows/{NAME}")
            before = page.seen()
            digest = on.certify(only_dear(FLOW))
            page.browser.read(
                "void (window.held = [], window.wait = (url) => url.includes('/history') "
                "&& new Promise((done) => window.held.push(done)))"
            )
            page.switch("flow-unit", "months")
            page.browser.until("window.held.length === 2")  # by place, and the goal's
            page.press("Arrange")
            page.key("customer", "ArrowDown")
            page.browser.read("void (window.wait = null, window.held.forEach((go) => go()))")
            page.browser.read("new Promise((done) => setTimeout(done, 1500))")
            seen = page.seen()  # nothing that was moved is lost
            assert seen["arranging"] and seen["digest"] == before["digest"]
            assert seen["boxes"] == before["boxes"]
            page.press("Cancel")
            holds_together(on, page, digest, before)

    async with product(postgres_config, pg_gateway, tmp_path) as run:
        await run(test)


async def test_a_stage_may_be_called_constructor(
    program: str, postgres_config: DatabaseConfig, pg_gateway: Any, tmp_path: Path
) -> None:
    def test(on: Product) -> None:
        moved, today = renamed(PLAIN, "returned", "constructor"), WORLD.following("workorder")
        with on.page(program) as page:
            for flow in (moved, told(renamed(today, "waiting", "constructor"), name=NAME)):
                on.certify(flow)
                page.open(
                    f"#flows/{NAME}/constructor", f"Object.hasOwn(({SEEN}).boxes, 'constructor')"
                )
                seen = page.seen()
                stock = on.get(f"{NAME}/metrics?by=place&from=2026-01-01&to=2026-02-01")["stock"]
                assert set(seen["boxes"]) == set(stock) and seen["picked"] == "constructor"
            # Of today's states: nothing entered, nothing left, nothing is late.
            tiles = page.browser.read(
                "[...document.querySelectorAll('.flow-tile h3, .flow-picked dt')]"
                ".map((one) => one.textContent)"
            )
            assert tiles == ["In the flow: workorder", "Standing"]

    async with product(postgres_config, pg_gateway, tmp_path) as run:
        await run(test)


async def test_an_amount_of_which_every_part_is_held_back_is_no_zero(
    program: str, postgres_config: DatabaseConfig, pg_gateway: Any, tmp_path: Path
) -> None:
    def test(on: Product) -> None:
        on.certify(PLAIN)
        with on.page(program) as page:
            page.open(f"#flows/{NAME}")
            # As it stood when two were approved, one was stored and no other place held any.
            page.set_day("2026-01-15")
            page.set_day(str(date.today() - timedelta(days=62)), "last")
            page.settle()
            asked = page.browser.read("window.asked.filter((one) => one.includes('by=place&from'))")
            amounts = on.get(f"{on.site}{asked[-1]}")["measures"]["amount"]["amount"].values()
            held = [one for one in amounts if one.get("below")]
            assert (
                len(held) == 2
                and [one["value"] for one in amounts if not one.get("below")] == [0] * 3
            )
            tile = page.browser.read(
                "[...document.querySelectorAll('.flow-tile:last-child span')]"
                ".map((one) => one.textContent)"
            )
            assert tile == ["–", f"{len(held)} held back"]

    async with product(postgres_config, pg_gateway, tmp_path, least=99) as run:
        await run(test)


#: Each lateness that is drawn: its words, and how far it stands inside its box.
LATENESS = """[...document.querySelectorAll('.flow-late')].map((text) => {
  const box = text.parentNode.querySelector('.flow-box').getBBox(), at = text.getBBox();
  return {
    said: text.textContent,
    inside: [at.x, at.y, box.width - at.x - at.width, box.height - at.y - at.height],
  };
})"""
#: Pairs of boxes that lie over each other.
OVER = """(() => {
  const all = [...document.querySelectorAll('.flow-box')].map((one) => one.getBoundingClientRect());
  return all.flatMap((a, i) => all.slice(i + 1).filter((b) =>
    a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom)).length;
})()"""


@pytest.mark.parametrize("wide", [1336, 700])
@pytest.mark.parametrize(
    ("language", "written"),
    [("en", "{0}% late of {1}"), ("tr", "%{0} geç, {1} girişten")],
)
async def test_how_late_a_place_is_stands_inside_its_box(
    language: str,
    written: str,
    wide: int,
    program: str,
    postgres_config: DatabaseConfig,
    pg_gateway: Any,
    tmp_path: Path,
) -> None:
    def test(on: Product) -> None:
        on.certify(FLOW)
        store = f"localStorage.setItem('truejoin-console-lang', '{language}');"
        with on.page(program, store, wide=wide) as page:
            for share, judged in ((0.125, 1234), (1, 1), (1, 12345), (0.05, 7)):
                page.browser.call(
                    "Page.addScriptToEvaluateOnNewDocument",
                    source="window.answer = (url, body) => { for (const one of "
                    "Object.values(body.late || {})) { "
                    f"one.share.value = {share}; one.judged.value = {judged}; }} }};",
                )
                page.open(f"#flows/{NAME}")
                late = page.browser.read(LATENESS)
                assert len(late) == 1
                number = f"{judged:,}".replace(",", "." if language == "tr" else ",")
                percent = {0.125: "13", 1: "100", 0.05: "5"}[share]
                assert late[0]["said"] == written.format(percent, number)
                assert min(late[0]["inside"]) >= 4, late
                assert page.browser.read(OVER) == 0
                assert (
                    page.browser.read("document.querySelectorAll('.flow-map [style]').length") == 0
                )

    async with product(postgres_config, pg_gateway, tmp_path) as run:
        await run(test)


async def test_a_crafted_address_opens_nothing_and_asks_for_nothing_else(
    program: str, postgres_config: DatabaseConfig, pg_gateway: Any, tmp_path: Path
) -> None:
    def test(on: Product) -> None:
        on.certify(PLAIN)
        notice = f"({SEEN}).notice"
        with on.page(program) as page:
            page.open("#flows/nothing", f"{notice}?.includes('There is no such flow.')")
            # A browser folds these two out of a path, written in full or not.
            for name in ("..", ".", "%2e%2e", f"{on.database}:.."):
                page.open(f"#flows/{name}", f"!!{notice} && !{notice}.includes('Loading')")
                assert page.seen()["notice"].startswith("There is no such flow."), name
                paths = page.browser.read(
                    "window.asked.map((one) => new URL(one, location).pathname)"
                )
                assert {one for one in paths if one.startswith(on.prefix)} == {f"{on.prefix}/flows"}
            # An address that names no screen, as one opens the console and from another screen.
            where = (
                "[document.title, ...[...document.querySelectorAll('main > *, [id^=view-]')]"
                ".filter((one) => !one.hidden).map((one) => one.id)].join(' ')"
            )
            stood = []
            for name in ("nothing", "constructor", "__proto__", "toString"):
                page.open(f"#{name}/x", "document.readyState === 'complete'")
                first = page.browser.read(where)
                page.open(f"#flows/{NAME}")
                page.browser.read(f"void (location.hash = '#{name}/x')")
                page.settle()
                stood.append((first, page.browser.read(where)))
                assert page.seen()["boxes"], name
            assert set(stood) == {stood[0]}

    async with product(postgres_config, pg_gateway, tmp_path) as run:
        await run(test)
