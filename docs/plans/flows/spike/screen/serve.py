"""Serves the product from source on made-up worlds, for the flow screen to be looked at and measured.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/screen/serve.py [--port 8811]
        [--least 1] [--none] [--open] [--folder /tmp/truejoin-screen]

It makes three databases of its own (their names end in the port, so that two servers can run
side by side) on the PostgreSQL at SCREEN_PG (host:port, 127.0.0.1:5544
where unset; the sample account flows/flows) each time it starts, and drops what was there
under those names:

- `screen_supply_…`: the supply world (tests/flows/fixtures/tedarik) as it is, with its flow
  certified with places, pictograms and a goal (`delivered`), and its work orders' flow, which keeps today only;
- `screen_customer_…`: the customer world (fixtures/musteri). Its rows are written for MySQL;
  sqlglot writes the same statements for PostgreSQL, and the definition is certified with the
  dialect changed, and with places, pictograms and a goal (`paid`);
- `screen_fifty_…`: a chain of fifty stages, for the timing: twenty records that pass through all
  of them in the last month, and twenty that go from the first to the third. That is fifty
  moves of twenty objects: 1,000 dots.

The worlds were written for the end of June 2026, and the screen shows the last thirty days.
So every date of the worlds is moved by the same whole number of days, which makes their
reading moment today's midnight; nothing else of the rows is touched.

`--least` is `settings.flows.min_group`; `--none` certifies nothing (the empty state); `--open`
turns authentication off, for a tool that opens an address and cannot sign in. The
server listens on 127.0.0.1 only. Every key and password here is a made-up sample.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import asyncpg
import sqlglot
import yaml

from tests.flows.adapters.test_places import PLACES
from tests.flows.support import load_world
from truejoin.adapters.outbound.flows.flow_files import write_flow
from truejoin.domain.flows.flow import Flow

HOST, PORT = os.environ.get("SCREEN_PG", "127.0.0.1:5544").split(":")
ICONS = {
    "tedarik": {
        "vendor": "delivery-truck", "warehouse": "inventory-management", "factory": "industry",
        "customer": "customer", "returned": "return",
    },
    "musteri": {
        "lead": "user", "offer": "document", "order": "shopping--cart", "cash": "money",
        "gone": "close--outline",
    },
}  # fmt: skip
#: The stage each world's flow is there to reach, as spike/goal/hand.yaml has it.
GOALS = {"tedarik": "delivered", "musteri": "paid"}
#: The end of June, as the worlds have it: what becomes today.
READ_AT = date(2026, 7, 1)
#: Made-up samples, for this server only.
KEYS = [
    {"key": "sample-screen-reader", "name": "reader", "permissions": ["read"]},
    {"key": "sample-screen-admin", "name": "admin", "permissions": ["read", "admin"]},
    {
        "key": "sample-screen-ruled", "name": "ruled", "permissions": ["read"],
        "row_filters": {"purchase_order": [{"column": "state", "value": "purchase"}]},
    },
]  # fmt: skip
STAGES = [f"step_{n:02d}" for n in range(1, 51)]


async def database(name: str, statements: list[str]) -> None:
    into = {"host": HOST, "port": int(PORT), "user": "flows", "password": "flows"}
    maker = await asyncpg.connect(**into, database="flows")
    await maker.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
    await maker.execute(f"CREATE DATABASE {name}")
    await maker.close()
    filled = await asyncpg.connect(**into, database=name)
    for statement in statements:
        await filled.execute(statement)
    await filled.close()


async def moved(name: str, days: int) -> None:
    """Every date of every table ``days`` later."""
    conn = await asyncpg.connect(
        host=HOST, port=int(PORT), user="flows", password="flows", database=name
    )
    dated: dict[str, list[str]] = {}
    for table, column in await conn.fetch(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = "
        "'public' AND data_type IN ('date', 'timestamp without time zone')"
    ):
        dated.setdefault(table, []).append(column)
    for table, columns in dated.items():
        sets = ", ".join(f'"{c}" = "{c}" + INTERVAL \'{days} days\'' for c in columns)
        await conn.execute(f'UPDATE "{table}" SET {sets}')
    await conn.close()


def certifiable(
    flow: Flow, places: dict[str, list[str]], icons: dict[str, str], goal: str | None = None
) -> str:
    raw = yaml.safe_load(write_flow(flow))
    of = {stage: place for place, stages in places.items() for stage in stages}
    for stage in raw["stages"]:
        if stage["id"] in of:
            stage["place"] = of[stage["id"]]
    raw["dialect"] = "postgres"
    if goal:
        raw["goal"] = goal
    if icons:
        raw["layout"] = {"icons": icons}
    return yaml.safe_dump(raw, sort_keys=False)


def fifty() -> tuple[list[str], str]:
    start = datetime.combine(date.today(), datetime.min.time()) - timedelta(days=27)
    columns = ", ".join(f"{stage} TIMESTAMP" for stage in STAGES)
    rows = []
    for n in range(1, 41):
        at = [start + timedelta(minutes=n * 7, hours=12 * k) for k in range(50)]
        passes = range(50) if n <= 20 else (0, 2)
        rows.append([str(n), *(f"'{at[k]}'" if k in passes else "NULL" for k in range(50))])
    values = ", ".join(f"({', '.join(row)})" for row in rows)
    flow = {
        "format": "truejoin-flow/0", "name": "fifty-steps", "dialect": "postgres",
        "follows": "record", "objects": {"record": {"table": "record", "key": "id"}},
        "stages": [
            {"id": s, "object": "record", "kind": "milestones", "at": s, "evidence": "human"}
            for s in STAGES
        ],
    }  # fmt: skip
    made = [
        f"CREATE TABLE record (id INTEGER PRIMARY KEY, {columns})",
        f"INSERT INTO record VALUES {values}",
    ]
    return made, yaml.safe_dump(flow, sort_keys=False)


def config(least: int, port: int, signed: bool) -> str:
    return yaml.safe_dump(
        {
            "databases": [
                {
                    "name": name, "type": "postgresql", "host": HOST, "port": int(PORT),
                    "database": f"screen_{name}_{port}", "username": "flows", "password": "flows",
                    "options": {"pool_size": 4, "ssl": False},
                }
                for name in ("supply", "customer", "fifty")
            ],
            "settings": {
                "auto_discover_tables": True,
                "auth": {"enabled": signed, "public_paths": ["/health"], "api_keys": KEYS},
                "audit": {"enabled": True, "file": "audit.jsonl"},
                "catalog": {"storage_path": "catalogs"},
                "flows": {"storage_path": "flows", "min_group": least},
            },
            "olap": {"memory_limit": "256MB", "threads": 1, "temp_directory": "tmp"},
        },
        sort_keys=False,
    )  # fmt: skip


async def load(port: int) -> dict[str, list[str]]:
    """The databases made and filled; the definitions to certify, by database."""
    definitions: dict[str, list[str]] = {}
    days = (date.today() - READ_AT).days
    for name, world_name in (("supply", "tedarik"), ("customer", "musteri")):
        world = load_world(world_name)
        said = [
            sqlglot.transpile(s, read=world.dialect, write="postgres")[0] for s in world.statements
        ]
        await database(f"screen_{name}_{port}", said)
        await moved(f"screen_{name}_{port}", days)
        definitions[name] = [
            certifiable(world.flow, PLACES[world_name], ICONS[world_name], GOALS[world_name])
        ]
        definitions[name] += [
            certifiable(flow, {}, {}) for flow in world.flows.values() if flow is not world.flow
        ]
    rows, flow = fifty()
    await database(f"screen_fifty_{port}", rows)
    definitions["fifty"] = [flow]
    return definitions


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8811)
    parser.add_argument("--least", type=int, default=1)
    parser.add_argument("--none", action="store_true")
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--folder", type=Path, default=Path("/tmp/truejoin-screen"))
    asked = parser.parse_args()
    folder = asked.folder / str(asked.port)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    (folder / "config.yaml").write_text(
        config(asked.least, asked.port, not asked.open), encoding="utf-8"
    )
    definitions = asyncio.run(load(asked.port))
    truejoin = [str(Path(sys.executable).with_name("truejoin"))]
    env = {
        **os.environ,
        "APP_ENV": "development",
        "PYTHONPATH": str(Path.cwd()),
        "TRUEJOIN_SECRET_KEY": "sample-secret-for-the-screen-only-0000",
    }
    for name, flows in ({} if asked.none else definitions).items():
        for number, text in enumerate(flows):
            file = folder / f"{name}-{number}.yaml"
            file.write_text(text, encoding="utf-8")
            command = [*truejoin, "flow", "-c", "config.yaml", "certify"]
            command += ["-d", name, "-f", str(file), "--by", "ayse"]
            done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True)
            if done.returncode:
                sys.exit(f"{name} {number}: {done.stdout[-3000:]}\n{done.stderr[-2000:]}")
            print(f"certified {file.name} on {name}", flush=True)
    print(f"http://127.0.0.1:{asked.port}/ui  keys: sample-screen-reader, sample-screen-admin", flush=True)
    os.chdir(folder)
    serve = ["serve", "-c", "config.yaml", "--host", "127.0.0.1", "--port", str(asked.port)]
    os.execve(truejoin[0], [*truejoin, *serve], env)


if __name__ == "__main__":
    main()
