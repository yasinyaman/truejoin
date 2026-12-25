"""The security check's own server: the sample worlds of spike/screen/serve.py, with masks.

    PYTHONPATH=. .venv/bin/python docs/plans/flows/evidence/phase-a2/security/serve_sec.py
        --port 8881 [--least 1] [--open] [--env development] [--dbs-of 8881] [--log DEBUG]

Ports 8881-8889 only. The databases are `screen_*_<port>` on the PostgreSQL at 127.0.0.1:5544
(sample account flows/flows); with --dbs-of they are another port's, left as they are. Beside
serve.py's it certifies `supply-plain` (the supply flow without its amount: it reads no masked
column), turns masking on and saves an approved catalog whose labels are

    purchase_order.amount_total -> money         (supply-chain reads it)
    purchase_order.name         -> person_name   (no flow reads it)
    res_partner.name            -> person_name   (no flow reads its table)

Every key and password here is a made-up sample, for this server only.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[6]
spec = importlib.util.spec_from_file_location(
    "screen_serve", ROOT / "docs/plans/flows/spike/screen/serve.py"
)
screen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screen)

from tests.flows.adapters.test_places import PLACES  # noqa: E402
from tests.flows.adapters.test_sqlglot_flow import changed  # noqa: E402
from tests.flows.support import load_world  # noqa: E402

RULES = {"purchase_order": [{"column": "state", "value": "purchase"}]}
TENANT_RULES = {"purchase_order": [{"column": "currency", "value": "${tenant}"}]}
KEYS = {
    "noread": {"permissions": ["query"]},
    "reader": {"permissions": ["read"], "roles": ["auditor"]},  # exempt of masks: sees all
    "admin": {"permissions": ["read", "admin"], "roles": ["auditor"]},
    "adminonly": {"permissions": ["admin"], "roles": ["auditor"]},
    "all": {"permissions": ["all"], "roles": ["auditor"]},
    "ruled": {"permissions": ["read"], "roles": ["auditor"], "row_filters": RULES},
    "ruled-admin": {"permissions": ["read", "admin"], "roles": ["auditor"], "row_filters": RULES},
    "masked": {"permissions": ["read"]},  # no role: money and person_name masked
    "masked-admin": {"permissions": ["read", "admin"]},
    "finance": {"permissions": ["read"], "roles": ["finance"]},  # person_name only
    "finance-admin": {"permissions": ["read", "admin"], "roles": ["finance"]},
    "tenant": {"permissions": ["read"], "roles": ["auditor"], "tenant": "EUR"},
    "tenant-ruled": {
        "permissions": ["read"], "roles": ["auditor"], "tenant": "EUR", "row_filters": TENANT_RULES,
    },
}  # fmt: skip
MASKING = {
    "enabled": True,
    "rules": {"money": "null", "person_name": "redact"},
    "by_role": {"finance": {"person_name": "redact"}},
    "exempt_roles": ["auditor"],
}
LABELS = {
    "purchase_order": {"amount_total": "money", "name": "person_name"},
    "res_partner": {"name": "person_name"},
}


def config(least: int, port: int, dbs: int, signed: bool) -> str:
    raw = yaml.safe_load(screen.config(least, port, signed))
    for database in raw["databases"]:
        database["database"] = f"screen_{database['name']}_{dbs}"
    raw["settings"]["auth"]["api_keys"] = [
        {"key": f"sample-sec-a2-{name}", "name": name, **key} for name, key in KEYS.items()
    ]
    raw["settings"]["masking"] = MASKING
    return yaml.safe_dump(raw, sort_keys=False)


def save_labels(folder: Path) -> None:
    from truejoin.adapters.outbound.catalog_store.file_store import CatalogFileStore
    from truejoin.domain.catalog.catalog import (
        CatalogStatus,
        ColumnCatalogEntry,
        DatabaseCatalog,
        TableCatalogEntry,
    )

    tables = {
        table: TableCatalogEntry(
            table_name=table,
            columns=[
                ColumnCatalogEntry(name=column, data_type="text", semantic_type=semantic)
                for column, semantic in columns.items()
            ],
        )
        for table, columns in LABELS.items()
    }
    catalog = DatabaseCatalog(database_name="supply", tables=tables, status=CatalogStatus.approved)
    CatalogFileStore(str(folder / "catalogs")).save(catalog)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--least", type=int, default=1)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--env", default="development")
    parser.add_argument("--dbs-of", type=int, default=None)
    parser.add_argument("--log", default="INFO")
    parser.add_argument("--no-labels", action="store_true")
    parser.add_argument("--folder", type=Path, default=Path("/tmp/sec-a2"))
    asked = parser.parse_args()
    assert 8881 <= asked.port <= 8889
    folder = asked.folder / str(asked.port)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    dbs = asked.dbs_of or asked.port
    (folder / "config.yaml").write_text(
        config(asked.least, asked.port, dbs, not asked.open), encoding="utf-8"
    )
    if asked.dbs_of is None:
        definitions = asyncio.run(screen.load(asked.port))
    else:
        definitions = {}
        for name, world_name in (("supply", "tedarik"), ("customer", "musteri")):
            world = load_world(world_name)
            definitions[name] = [
                screen.certifiable(
                    world.flow, PLACES[world_name], screen.ICONS[world_name], screen.GOALS[world_name]
                )
            ]
            definitions[name] += [
                screen.certifiable(flow, {}, {}) for flow in world.flows.values() if flow is not world.flow
            ]
        definitions["fifty"] = [screen.fifty()[1]]
    supply = load_world("tedarik")
    plain = changed(supply.flow, name="supply-plain", measures={})
    definitions["supply"].append(
        screen.certifiable(plain, PLACES["tedarik"], screen.ICONS["tedarik"], screen.GOALS["tedarik"])
    )
    if not asked.no_labels:
        save_labels(folder)
    truejoin = [str(Path(sys.executable).with_name("truejoin"))]
    env = {
        **os.environ,
        "APP_ENV": "development",
        "PYTHONPATH": str(ROOT),
        "TRUEJOIN_SECRET_KEY": "sample-secret-for-the-security-check-only-0000",
        "LOG_LEVEL": asked.log,
    }
    for name, flows in definitions.items():
        for number, text in enumerate(flows):
            file = folder / f"{name}-{number}.yaml"
            file.write_text(text, encoding="utf-8")
            command = [*truejoin, "flow", "-c", "config.yaml", "certify"]
            command += ["-d", name, "-f", str(file), "--by", "ayse"]
            done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True)
            if done.returncode:
                sys.exit(f"{name} {number}: {done.stdout[-3000:]}\n{done.stderr[-2000:]}")
            print(f"certified {file.name} on {name}", flush=True)
    env["APP_ENV"] = asked.env
    print(f"http://127.0.0.1:{asked.port}/ui  folder {folder}", flush=True)
    os.chdir(folder)
    serve = ["serve", "-c", "config.yaml", "--host", "127.0.0.1", "--port", str(asked.port)]
    os.execve(truejoin[0], [*truejoin, *serve], env)


if __name__ == "__main__":
    main()
