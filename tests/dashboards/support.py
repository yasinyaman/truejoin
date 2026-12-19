"""The worlds the dashboards tests run on.

The machinery (a world, a DuckDB that speaks its dialect, the check that a
profile reads it as worked out by hand) lives in ``bench.discovery.worlds``,
where the discovery benchmark uses it too. These two are the worlds the code
may be developed against; the held-out ones are not loaded from here.
"""

from __future__ import annotations

from pathlib import Path

from bench.discovery.worlds import (
    ENGINE_OF,
    DuckDbSpeaking,
    KeysHidden,
    Speaking,
    World,
    WorldGateway,
    check_world,
    ident,
    load_world_from,
    money,
)

FIXTURES = Path(__file__).parent / "fixtures"
WORLDS = ("odoo", "erpnext")

__all__ = [
    "FIXTURES",
    "KeysHidden",
    "WORLDS",
    "DuckDbSpeaking",
    "ENGINE_OF",
    "Speaking",
    "World",
    "WorldGateway",
    "check_world",
    "ident",
    "load_world",
    "money",
]


def load_world(name: str) -> World:
    assert name in WORLDS, f"{name} is not a world the tests may see"
    return load_world_from(FIXTURES / name)
