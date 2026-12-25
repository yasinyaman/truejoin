"""Point 3: names a definition may give (place, stage, goal, icon, position) and what they become in
the SQL; and tables called as a step.   PYTHONPATH=. .venv/bin/python v2_names.py > v2.txt"""
import yaml
from tests.flows.adapters.test_places import PLACES
from tests.flows.support import load_world
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.adapters.outbound.sqlglot_flow import STEPS, SqlglotFlowCompiler, _refuse_steps
from truejoin.ports.flow_sql import FlowSqlError
BASE = yaml.safe_load(write_flow(load_world("tedarik").flow))
C = SqlglotFlowCompiler()
def said(f):
    try: return "ACCEPTED", f()
    except Exception as e: return "refused", f"{type(e).__name__}: {str(e)[:150]!r}"
def flow(**k):
    raw = yaml.safe_load(yaml.safe_dump(BASE))
    if "place" in k: raw["stages"][0]["place"] = k["place"]
    if "stage" in k: raw["stages"][-1]["id"] = k["stage"]; raw.pop("layout", None)
    if "goal" in k: raw["goal"] = k["goal"]
    if "layout" in k: raw["layout"] = k["layout"]
    return read_flow(yaml.safe_dump(raw, allow_unicode=True), "x.yaml")
NAMES = {"quote": "a'b", "sql": "x' OR '1'='1", "comment": "x--", "block": "x/*", "semicolon": "x;drop", "mark": "x:at", "space": "a b",
  "newline inside": "a\nb", "newline at the end": "vendor\n", "upper": "Vendor", "cyrillic": "vеndor", "full-width": "ｖendor", "dotless": "vındor",
  "html": "<img src=x onerror=alert(1)>", "path": "../x", "empty": "", "number": 7, "true": True, "null byte": "a\0b", "proto": "__proto__",
  "constructor": "constructor", "as a step": "tj_entries", "short step": "entries", "keyword": "select", "a stage": "approved", "5000 letters": "a" * 5000}
print("== a name, as a place, as a stage's id, as the goal")
for label, name in NAMES.items():
    for as_ in ("place", "stage", "goal"):
        verdict, out = said(lambda: flow(**{as_: name}))
        print(f"{label:20} {as_:6} {verdict:9}", "" if verdict == "ACCEPTED" else out[:170])
        if verdict == "ACCEPTED" and as_ != "goal":
            for by in ("stage", "place"):
                v, sql = said(lambda: C.compile(out, by=by).whole.query.sql)
                h, past = said(lambda: C.history(out, 2, by).query.sql)
                lines = [x.strip()[:90] for x in (sql if v == "ACCEPTED" else "").splitlines() if str(name)[:40] in x][:2]
                print(f"{'':28}by {by}: whole {v}, history {h}; written as {lines}" + (f" {sql}" if v != "ACCEPTED" else ""))
print("== icons and positions")
for label, layout in {"no such icon": {"icons": {"requested": "x"}}, "icon as path": {"icons": {"requested": "../../user"}}, "icon markup": {"icons": {"requested": "<svg onload=alert(1)>"}},
  "icon of nothing": {"icons": {"nobody": "box"}}, "icon proto": {"icons": {"requested": "constructor"}}, "nan": {"positions": {"requested": [float("nan"), 0]}}, "words": {"positions": {"requested": ["a", 0]}},
  "place without places": {"place_positions": {"vendor": [0, 0]}}, "huge": {"positions": {"requested": [1e300, 0]}}, "unknown key": {"style": "x"}}.items():
    verdict, out = said(lambda: flow(layout=layout))
    print(f"{label:22} {verdict:9}", out if verdict != "ACCEPTED" else dict(positions=out.layout.positions, icons=out.layout.icons, places=out.layout.place_positions))
print("== tables called as a step")
for t in ["tj_entries", "TJ_ENTRIES", "tj_documents_2", "tj_documents_02", "tj_documents_2_3", "tj_entries ", "ｔj_entries", "tj_entrıes", "tj_entríes", "public.tj_entries", "tj_entries\u200b", "tj_entries\u00ad", "tj_entries\0", "tj_entrіes (cyrillic i)", "tj_new", "entries"]:
    verdict, out = said(lambda: _refuse_steps([t])); print(f"{t!r:32} {verdict}")
print(len(STEPS), "steps")
