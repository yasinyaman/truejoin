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
import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

from bench.discovery.worlds import Speaking, ident
from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.browser import Browser, required_chrome
from tests.flows.support import FlowWorld, aimed, load_world
from truejoin.application.settings import DatabaseConfig, Settings
from truejoin.bootstrap import build_container

pytestmark = pytest.mark.integration

KEY = "sample-smoke-reader"
#: The moment the world was written to be read at: what becomes today.
READ_AT = date(2026, 7, 1)

#: Runs before the page's own scripts: signs in, and listens for what breaks the policy.
FIRST = f"""
sessionStorage.setItem('truejoin-console-key', {json.dumps(KEY)});
window.violations = [];
document.addEventListener('securitypolicyviolation', (e) =>
  window.violations.push(`${{e.violatedDirective}} ${{e.blockedURI}} ${{e.sourceFile}}:${{e.lineNumber}}`));
"""
DRAWN = """
document.querySelectorAll('.flow-place .flow-stock').length > 0
  && !!document.querySelector('.flow-tile .big')?.textContent
  && !!document.querySelector('.flow-weeks table')
"""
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


async def _bring_to_today(gateway: Any, world: FlowWorld, schema: str) -> None:
    """Moves every date of the world's own tables by one whole number of days: the screen
    shows the last thirty."""
    days = (date.today() - READ_AT).days
    dated: dict[str, list[str]] = {}
    for column in await gateway.execute_query(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = :schema AND (data_type = 'date' OR data_type LIKE 'timestamp%')",
        {"schema": schema},
    ):
        if column["table_name"] in world.tables:
            dated.setdefault(column["table_name"], []).append(column["column_name"])
    assert dated
    for table, columns in dated.items():
        names = [ident(world.dialect, column) for column in columns]
        sets = ", ".join(f"{name} = {name} + :days * INTERVAL '1 day'" for name in names)
        await gateway.execute_query(
            f"UPDATE {ident(world.dialect, table)} SET {sets}", {"days": days}
        )


def _free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return one.getsockname()[1]


@contextmanager
def _served(folder: Path, config: dict[str, Any]) -> Iterator[str]:
    """`truejoin serve` on ``config``, answering; gone when left."""
    (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    port, log = _free_port(), folder / "serve.log"
    command = [str(Path(sys.executable).with_name("truejoin")), "serve", "-c", "config.yaml"]
    command += ["--host", "127.0.0.1", "--port", str(port)]
    env = {
        **os.environ,
        "APP_ENV": "development",
        "TRUEJOIN_SECRET_KEY": "sample-secret-for-the-smoke-test-only",
    }
    with log.open("wb") as said:
        server = subprocess.Popen(
            command, cwd=folder, env=env, stdout=said, stderr=subprocess.STDOUT
        )
    site = f"http://127.0.0.1:{port}"
    try:
        end = time.monotonic() + 60
        while not _healthy(site):
            told = f"\n{log.read_text(encoding='utf-8', errors='replace')[-3000:]}"
            assert server.poll() is None, f"the server ended with {server.returncode}{told}"
            assert time.monotonic() < end, f"the server did not answer in 60 seconds{told}"
            time.sleep(0.2)
        yield site
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def _healthy(site: str) -> bool:
    try:
        return httpx.get(f"{site}/health", trust_env=False).status_code == 200
    except httpx.TransportError:
        return False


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
        browser.call("Page.addScriptToEvaluateOnNewDocument", source=FIRST)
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
    with httpx.Client(headers={"X-API-Key": KEY}, trust_env=False) as routes:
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
    config = {
        "databases": [postgres_config.model_dump(mode="json")],
        "settings": {
            "auto_discover_tables": True,
            "auth": {
                "enabled": True,
                "public_paths": ["/health"],
                "api_keys": [{"key": KEY, "name": "reader", "permissions": ["read"]}],
            },
            "catalog": {"storage_path": str(tmp_path / "catalogs")},
            "flows": {"storage_path": str(tmp_path / "flows"), "min_group": 1},
        },
        "olap": {
            "memory_limit": "256MB",
            "threads": 1,
            "temp_directory": str(tmp_path / "olap"),
        },
    }
    settings = Settings.model_validate(config)
    prefix = settings.settings.api_prefix
    database = Speaking(pg_gateway)
    await database.hold(world)
    try:
        schema = postgres_config.options.get("schema", "public")
        await _bring_to_today(pg_gateway, world, schema)
        await build_container(settings).flows.certify(flow, postgres_config.name, by="ayse")

        def look() -> None:
            with _served(tmp_path, config) as site:
                _hold_the_screen(site, prefix, flow.name, browser_program, record_property)

        await asyncio.to_thread(look)
    finally:
        await database.forget(world)
