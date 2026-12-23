"""Digests, compiled SQL and presets of everything in the repository, as one text."""

import hashlib, json
from pathlib import Path
import yaml
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
import inspect

ROOT = Path.cwd()
SP = ROOT / "docs/plans/flows/spike"
files = sorted(
    f
    for p in (
        "tests/flows/fixtures",
        "docker/smoke/flows",
        "scripts/demo",
        "docs/plans/flows/spike",
    )
    for f in (ROOT / p).rglob("*.yaml")
    if "truejoin-flow/" in f.read_text("utf-8")
)
RULES = [
    {},
    {"entry": "last"},
    {"backdated": "kept"},
    {"days": "calendar"},
    {"due_day": "end"},
    {"grace_days": 3},
    {"shared": "equal"},
]
n = 0
for f in files:
    raw = yaml.safe_load(f.read_text("utf-8"))
    if "flow" in raw:
        raw = raw["flow"]
    try:
        flow = read_flow(yaml.safe_dump(raw, sort_keys=False, allow_unicode=True))
    except Exception as e:
        print(f.relative_to(ROOT), "refused", type(e).__name__, str(e)[:200])
        continue
    print(f.relative_to(ROOT), flow.definition, flow.digest, flow.status)
    for d in ("postgres", "mysql", "tsql", "oracle"):
        for r in RULES:
            one = flow.model_copy(update={"dialect": d, "rules": r, "preset": None})
            try:
                q = SqlglotFlowCompiler().compile(one).queries
                n += len(q)
                text = json.dumps(
                    [[str(k), v.sql, list(v.columns), list(v.moments)] for k, v in q.items()]
                )
            except Exception as e:
                text = f"{type(e).__name__}: {e}"
            print(" ", d, r, one.definition, hashlib.sha256(text.encode()).hexdigest())
print("statements", n)
for firm, pack in (
    (None, None),
    (SP / "presets/firm", SP / "presets/packaged"),
    (SP / "tuning/presets", None),
):
    found = PresetFiles(firm, package=pack).found()
    for name in sorted(found.usable):
        print(name, found.usable[name], found.rules_of(name), found.sources_of(name))
    for one in sorted(found.refused, key=lambda o: o.where):
        print(one)
