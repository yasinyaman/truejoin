"""Serves the product from source on the reviewer's own world (own_world.py), on PostgreSQL 16.

    PYTHONPATH=. .venv/bin/python docs/plans/flows/evidence/phase-a2/review/serve_own.py --port 8871 [--least 1] [--no-serve]

Databases rev_own_<port> (and rev_two_<port>, the same world again, for a flow two databases have).
Keys are made-up samples. Folder /tmp/rev-a2/<port>.
"""
import argparse, asyncio, os, shutil, subprocess, sys
from pathlib import Path
import asyncpg, yaml
sys.path.insert(0, str(Path(__file__).parent))
from own_world import STATEMENTS, definition

PG = dict(host="127.0.0.1", port=5544, user="flows", password="flows")
KEYS = [
    {"key": "sample-screen-reader", "name": "reader", "permissions": ["read"]},
    {"key": "sample-screen-admin", "name": "admin", "permissions": ["read", "admin"]},
    {"key": "sample-screen-admin2", "name": "admin2", "permissions": ["read", "admin"]},
    {"key": "sample-screen-ruled", "name": "ruled", "permissions": ["read"], "row_filters": {"ord": [{"column": "state", "value": "open"}]}},
]

async def database(name):
    maker = await asyncpg.connect(**PG, database="flows")
    await maker.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
    await maker.execute(f"CREATE DATABASE {name}")
    await maker.close()
    c = await asyncpg.connect(**PG, database=name)
    for s in STATEMENTS:
        await c.execute(s)
    await c.close()

def config(least, port):
    return yaml.safe_dump({
        "databases": [{"name": n, "type": "postgresql", "host": PG["host"], "port": PG["port"], "database": f"rev_{n}_{port}",
                       "username": "flows", "password": "flows", "options": {"pool_size": 4, "ssl": False}} for n in ("own", "two")],
        "settings": {"auto_discover_tables": True,
                     "auth": {"enabled": True, "public_paths": ["/health"], "api_keys": KEYS},
                     "audit": {"enabled": True, "file": "audit.jsonl"},
                     "catalog": {"storage_path": "catalogs"},
                     "flows": {"storage_path": "flows", "min_group": least}},
        "olap": {"memory_limit": "256MB", "threads": 1, "temp_directory": "tmp"}}, sort_keys=False)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8871); p.add_argument("--least", type=int, default=1)
    p.add_argument("--no-serve", action="store_true"); p.add_argument("--extra", action="store_true")
    a = p.parse_args()
    folder = Path("/tmp/rev-a2") / str(a.port)
    shutil.rmtree(folder, ignore_errors=True); folder.mkdir(parents=True)
    (folder / "config.yaml").write_text(config(a.least, a.port))
    for n in ("own", "two"):
        asyncio.run(database(f"rev_{n}_{a.port}"))
    truejoin = str(Path(sys.executable).with_name("truejoin"))
    env = {**os.environ, "APP_ENV": "development", "PYTHONPATH": str(Path.cwd()), "TRUEJOIN_SECRET_KEY": "sample-secret-for-the-review-only-0000"}
    flows = {"own": [definition()], "two": []}
    if a.extra:
        flows["own"].append(definition(name="no places", goal=None, places=False))
        flows["two"].append(definition(name="shared name", goal="requested"))
        flows["own"].append(definition(name="shared name", goal="sent_back",
                                       layout={"icons": {"vendor": "delivery-truck", "warehouse": "inventory-management", "delivered": "customer"}}))
    for name, defs in flows.items():
        for i, d in enumerate(defs):
            f = folder / f"{name}-{i}.yaml"; f.write_text(yaml.safe_dump(d, sort_keys=False))
            done = subprocess.run([truejoin, "flow", "-c", "config.yaml", "certify", "-d", name, "-f", str(f), "--by", "reviewer"], cwd=folder, env=env, capture_output=True, text=True)
            print(f"--- certify {f.name} on {name}: exit {done.returncode}\n{done.stdout[-2500:]}{done.stderr[-1500:]}", flush=True)
            if done.returncode: sys.exit(1)
    if a.no_serve: return
    os.chdir(folder)
    os.execve(truejoin, [truejoin, "serve", "-c", "config.yaml", "--host", "127.0.0.1", "--port", str(a.port)], env)

main()
