"""The Flows screen in a real browser, under the content policy the product serves.

The product as it is run: the supply world in PostgreSQL, its flow certified, `truejoin
serve` in a process of its own with authentication on, and a headless Chrome that opens the
flow with a reader's key. Skipped where there is no Chrome (``tests/flows/browser.py``).

What is held is what does not depend on the machine: what is drawn is what the routes
answer, the policy is broken nowhere, no script throws and the page asks nobody but its
server. The time between frames is read, printed and recorded (``frame_p95_ms``) and not
held: its threshold in ``bench/flows/thresholds.yaml`` is for the owner's machine and 1,000
moving dots, and neither is here. That is ``docs/plans/flows/spike/screen/measure.mjs``'s.

Every key and secret here is a made-up sample.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from bench.discovery.worlds import Speaking
from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.browser import Browser, required_chrome
from tests.flows.serving import DRAWN, READER, bring_to_today, config_of, served, signed_in
from tests.flows.support import aimed, load_world
from truejoin.application.settings import DatabaseConfig, Settings
from truejoin.bootstrap import build_container

pytestmark = pytest.mark.integration

FRAMES = """
new Promise((done) => {
  const at = [];
  const one = (now) => {
    at.push(now);
    now - at[0] < 2000 ? requestAnimationFrame(one) : done(at);
  };
  requestAnimationFrame(one);
})
"""
ASKED = "performance.getEntriesByType('resource').map((r) => r.name)"


@pytest.fixture(scope="module")
def browser_program() -> str:
    return required_chrome()


def _hold_the_screen(
    site: str, prefix: str, flow: str, program: str, record: Callable[[str, object], None]
) -> None:
    with Browser(program) as browser:
        browser.call(
            "Emulation.setDeviceMetricsOverride",
            width=1336,
            height=960,
            deviceScaleFactor=1,
            mobile=False,
        )
        browser.call("Page.addScriptToEvaluateOnNewDocument", source=signed_in(READER))
        browser.call("Page.navigate", url=f"{site}/ui#flows/{flow}")
        browser.until(DRAWN)
        boxes = browser.read("document.querySelectorAll('.flow-place').length")
        tile = browser.read("document.querySelector('.flow-tile .big').textContent")
        frames = browser.read(FRAMES)
        asked = browser.read(ASKED)
        violations = browser.read("window.violations")
        thrown = list(browser.thrown)

        # Neither count proves anything unless it can see one.
        browser.read(
            "document.body.appendChild(document.createElement('i'))"
            ".setAttribute('style', 'color: red')"
        )
        browser.read("setTimeout(() => { throw new Error('planted') })")
        browser.read("new Promise((done) => setTimeout(done, 200))")
        planted = browser.read("window.violations")[len(violations) :]
        planted_thrown = browser.thrown[len(thrown) :]

    # A helper process may outlive the browser by a moment.
    end = time.monotonic() + 5
    while browser.left() and time.monotonic() < end:
        time.sleep(0.05)
    assert browser.left() == []
    assert not browser.folder.exists()

    gaps = sorted(after - before for before, after in zip(frames, frames[1:], strict=False))
    p95 = round(gaps[int(len(gaps) * 0.95) - 1], 1) if gaps else None
    record("frame_p95_ms", p95)
    print(f"{len(frames)} frames in two seconds, p95 {p95} ms (read, not held)")

    assert not violations, "the content policy was broken:\n" + "\n".join(violations)
    assert len(planted) >= 1, "a planted style attribute was not seen"
    assert not thrown, "the page's scripts threw:\n" + "\n".join(thrown)
    assert any("planted" in one for one in planted_thrown), "a planted error was not seen"
    assert [address for address in asked if not address.startswith(f"{site}/")] == []
    assert len(frames) >= 30

    # The figures by the routes, at the very address the screen asked.
    by_place = [address for address in asked if "/metrics?" in address and "by=place" in address]
    assert by_place, asked
    with httpx.Client(headers={"X-API-Key": READER}, trust_env=False) as routes:
        look = routes.get(f"{site}{prefix}/flows/{flow}").raise_for_status().json()
        figures = routes.get(by_place[0]).raise_for_status().json()
    assert boxes == len(look["places"]) > 0
    counted = figures["counted"]["value"]
    assert counted > 0
    assert tile.replace(",", "") == str(counted)


async def test_the_flow_screen_is_drawn_under_its_content_policy(
    browser_program: str,
    postgres_config: DatabaseConfig,
    pg_gateway: Any,
    tmp_path: Path,
    record_property: Callable[[str, object], None],
) -> None:
    world = load_world("tedarik")
    flow = aimed(world, gathered(world.flow, PLACES["tedarik"]))
    config = config_of(postgres_config, tmp_path)
    settings = Settings.model_validate(config)
    prefix = settings.settings.api_prefix
    database = Speaking(pg_gateway)
    await database.hold(world)
    try:
        schema = postgres_config.options.get("schema", "public")
        await bring_to_today(pg_gateway, world, schema)
        await build_container(settings).flows.certify(flow, postgres_config.name, by="ayse")

        def look() -> None:
            with served(tmp_path, config) as site:
                _hold_the_screen(site, prefix, flow.name, browser_program, record_property)

        await asyncio.to_thread(look)
    finally:
        await database.forget(world)
