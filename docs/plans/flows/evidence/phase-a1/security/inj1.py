"""Hostile names in a definition: what SQL comes out, per dialect."""
import copy, sys, yaml
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler

BASE = yaml.safe_load(open("/home/claude/truejoin/tests/flows/fixtures/tedarik/flows/supply-chain.yaml"))

def compile_all(raw, dialect):
    raw = copy.deepcopy(raw); raw["dialect"] = dialect
    flow = read_flow(yaml.safe_dump(raw))
    out = {}
    for (fig, of), q in SqlglotFlowCompiler().compile(flow).queries.items():
        out[f"fig:{fig}:{of}"] = q.sql
    for (chk, of), q in SqlglotFlowCheckCompiler().compile(flow).queries.items():
        out[f"chk:{chk}:{of}"] = q.sql
    return out

def attempt(label, mutate, needle, dialects=("postgres","mysql","tsql","oracle")):
    for d in dialects:
        raw = copy.deepcopy(BASE)
        mutate(raw)
        try:
            out = compile_all(raw, d)
        except Exception as e:
            print(f"[{label}/{d}] REFUSED {type(e).__name__}: {str(e)[:150]}")
            continue
        hits = [(k, s) for k, s in out.items() if needle in s]
        print(f"[{label}/{d}] COMPILED, {len(hits)} statements hold the needle")
        for k, s in hits[:1]:
            for line in s.splitlines():
                if needle in line:
                    print("     ", k, "|", line.strip()[:200]); break

if __name__ == "__main__":
    # 1. table name with each dialect's closing quote
    for q, name in (('"', 'dq'), ('`', 'bt'), (']', 'br'), ("'", 'sq')):
        attempt(f"table-{name}", lambda r, q=q: r["objects"]["order"].__setitem__("table", f"purchase_order{q} x; DROP TABLE t; --"), "DROP")
    # 2. key / at / share / match column names
    for q, name in (('"', 'dq'), ('`', 'bt'), (']', 'br')):
        attempt(f"key-{name}", lambda r, q=q: r["objects"]["order"].__setitem__("key", f"id{q}; DROP TABLE t; --"), "DROP")
        attempt(f"at-{name}", lambda r, q=q: r["stages"][0].__setitem__("at", f"date_order{q}) ; DROP TABLE t; --"), "DROP")
        attempt(f"share-{name}", lambda r, q=q: r["links"]["material_of_production"].__setitem__("share", f"qty{q} ; DROP TABLE t; --"), "DROP")
        attempt(f"match-{name}", lambda r, q=q: r["links"]["receipt_of_order"].__setitem__("match", {f"purchase_id{q} OR 1=1 --": "id"}), "1=1")
    # 3. names the binder could take for a value
    attempt("key-colon", lambda r: r["objects"]["order"].__setitem__("key", "id :at"), ":at\"")
    attempt("table-colon", lambda r: r["objects"]["order"].__setitem__("table", "po :at"), "po :at")
    attempt("table-percent", lambda r: r["objects"]["order"].__setitem__("table", "po%s"), "po%")
    attempt("table-backslash", lambda r: r["objects"]["order"].__setitem__("table", "po\\"), "po\\")
    attempt("late-col", lambda r: r["late"][0]["after"][0].__setitem__("column", 'date_planned" FROM x; --'), "FROM x")
