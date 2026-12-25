"""The product as it is run, for a test that opens it in a browser: a world in PostgreSQL
brought to today, its settings, and `truejoin serve` in a process of its own.

Every key and secret here is a made-up sample.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import yaml

from bench.discovery.worlds import ident
from tests.flows.support import FlowWorld
from truejoin.application.settings import DatabaseConfig

READER, ADMIN = "sample-smoke-reader", "sample-smoke-admin"
#: The moment the worlds were written to be read at: what becomes today.
READ_AT = date(2026, 7, 1)
#: True on the page once the open flow is drawn, its eight buckets too.
DRAWN = """
document.querySelectorAll('.flow-place .flow-stock').length > 0
  && !!document.querySelector('.flow-tile .big')?.textContent
  && !!document.querySelector('.flow-weeks table')
"""


def signed_in(key: str) -> str:
    """Runs before the page's own scripts: signs in, and listens for what breaks the policy."""
    return f"""
sessionStorage.setItem('truejoin-console-key', {json.dumps(key)});
window.violations = [];
document.addEventListener('securitypolicyviolation', (e) =>
  window.violations.push(`${{e.violatedDirective}} ${{e.blockedURI}} ${{e.sourceFile}}:${{e.lineNumber}}`));
"""


def config_of(database: DatabaseConfig, folder: Path, least: int = 1) -> dict[str, Any]:
    """The settings of a server on ``database`` that keeps what it writes in ``folder``."""
    return {
        "databases": [database.model_dump(mode="json")],
        "settings": {
            "auto_discover_tables": True,
            "auth": {
                "enabled": True,
                "public_paths": ["/health"],
                "api_keys": [
                    {"key": READER, "name": "reader", "permissions": ["read"]},
                    {"key": ADMIN, "name": "admin", "permissions": ["read", "admin"]},
                ],
            },
            "catalog": {"storage_path": str(folder / "catalogs")},
            "flows": {"storage_path": str(folder / "flows"), "min_group": least},
        },
        "olap": {
            "memory_limit": "256MB",
            "threads": 1,
            "temp_directory": str(folder / "olap"),
        },
    }


async def bring_to_today(gateway: Any, world: FlowWorld, schema: str) -> None:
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


def free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return one.getsockname()[1]


@contextmanager
def served(folder: Path, config: dict[str, Any]) -> Iterator[str]:
    """`truejoin serve` on ``config``, answering; gone when left."""
    (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    port, log = free_port(), folder / "serve.log"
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
