"""Every statement (figures and checks) of the worlds' flows under several rule sets, four dialects: a hash each."""
import hashlib, itertools, json, sys
from tests.flows.adapters.test_flow_rules import ruled
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import load_world
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler

RULES = {"default": {}, "last": {"entry": "last"}, "kept": {"backdated": "kept"}, "calendar": {"days": "calendar"},
         "end+grace": {"due_day": "end", "grace_days": 3}, "equal": {"shared": "equal"},
         "all": {"entry": "last", "backdated": "kept", "days": "calendar", "due_day": "end", "grace_days": 7, "shared": "equal"}}
out = {}
for world_name in ("tedarik", "musteri"):
    world = load_world(world_name)
    for flow_name, flow in world.flows.items():
        for label, rules in RULES.items():
            for dialect in DIALECTS:
                try:
                    f = changed(ruled(flow, **rules), dialect=dialect) if rules else changed(flow, dialect=dialect)
                    texts = []
                    for writer in (SqlglotFlowCompiler(), SqlglotFlowCheckCompiler()):
                        compiled = writer.compile(f)
                        texts += sorted(f"{k}\n{q.sql}" for k, q in compiled.queries.items())
                    out[f"{world_name}/{flow_name}/{label}/{dialect}"] = [len(texts), hashlib.sha256("\n\n".join(texts).encode()).hexdigest()[:16], f.digest if hasattr(f, "digest") else ""]
                except Exception as error:
                    out[f"{world_name}/{flow_name}/{label}/{dialect}"] = ["error", type(error).__name__, str(error)[:60]]
json.dump(out, open(sys.argv[1], "w"), indent=0, sort_keys=True)
print(len(out), "flows compiled;", sum(v[0] for v in out.values() if isinstance(v[0], int)), "statements")
