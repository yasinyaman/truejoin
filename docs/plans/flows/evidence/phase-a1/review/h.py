"""Harness: compile a flow, run its figures on DuckDB (transpiled from the flow's dialect)."""
import re, sys, time
from datetime import datetime
import duckdb, sqlglot
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler

def lit(v, dialect="postgres"):
    if isinstance(v, datetime):
        kind = {"tsql": "DATETIME2", "mysql": "DATETIME(6)"}.get(dialect, "TIMESTAMP")
        return f"CAST('{v.isoformat(sep=' ')}' AS {kind})"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"

def run(con, q, dialect, **given):
    vals = q.bind({k: given[k] for k in q.takes})
    sql = q.sql
    for k, v in sorted(vals.items(), key=lambda kv: -len(kv[0])):
        sql = re.sub(rf"(?<![\w:]):{k}\b", lit(v, dialect).replace("\\", "\\\\"), sql)
    (t,) = sqlglot.transpile(sql, read=dialect, write="duckdb")
    return con.execute(t).fetchall()

def figures(flow_text, setup, at, start=None, end=None, dialects=None, only=None, show=False):
    out = {}
    for d in dialects or ("postgres", "mysql", "tsql", "oracle"):
        flow = read_flow(flow_text.replace("DIALECT", d))
        con = duckdb.connect()
        for s in setup:
            con.execute(s)
        comp = SqlglotFlowCompiler().compile(flow)
        res = {}
        for (fig, of), q in comp.queries.items():
            if only and fig not in only:
                continue
            if show:
                print(f"--- {d} {fig} {of}\n{q.sql}")
            try:
                res[(fig, of)] = sorted(run(con, q, d, at=at, **{"from": start or datetime(1900,1,1), "to": end or at}), key=repr)
            except Exception as e:
                res[(fig, of)] = f"ERR {type(e).__name__}: {str(e)[:200]}"
        out[d] = res
    return out

def checks(flow_text, setup, at, dialects=None, least=5, minutes=0, only=None, show=False):
    out = {}
    for d in dialects or ("postgres", "mysql", "tsql", "oracle"):
        flow = read_flow(flow_text.replace("DIALECT", d))
        con = duckdb.connect()
        for s in setup:
            con.execute(s)
        comp = SqlglotFlowCheckCompiler().compile(flow)
        res = {}
        for (chk, of), q in comp.queries.items():
            if only and chk not in only:
                continue
            if show:
                print(f"--- {d} {chk} {of}\n{q.sql}")
            try:
                res[(chk, of)] = sorted(run(con, q, d, at=at, least=least, minutes=minutes), key=repr)
            except Exception as e:
                res[(chk, of)] = f"ERR {type(e).__name__}: {str(e)[:200]}"
        out[d] = res
    return out

def show(out):
    base = None
    for d, res in out.items():
        if base is None:
            base = res
            print(f"[{d}]")
            for k, v in res.items():
                print("  ", k, v)
        else:
            diffs = {k: (v, base.get(k)) for k, v in res.items() if v != base.get(k)}
            print(f"[{d}] " + ("same as first" if not diffs else "DIFFERS:"))
            for k, (v, b) in diffs.items():
                print("  ", k, v, " vs ", b)
