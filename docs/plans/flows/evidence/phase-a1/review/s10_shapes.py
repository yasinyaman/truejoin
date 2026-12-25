"""Random definitions over one small schema: every figure and every check, in four dialects,
run on DuckDB through the product's own checker and figure reader. Looks for what does not
run or is not answered, not for wrong numbers."""
import asyncio, random, sys, traceback
sys.path.insert(0, "/tmp/review-a1")
from collections import Counter
from datetime import datetime
import duckdb, sqlglot, yaml
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.application.flows.service import _Asking, _figures

ENGINE = {"postgres": "postgresql", "mysql": "mysql", "tsql": "mssql", "oracle": "oracle"}
SETUP = [
 "create table t(id int, a_at timestamp, b_at date, state text, amount decimal(12,2), cur text)",
 "create table doc(id int, t_id int, d_at timestamp, due date, total decimal(12,2), cur text, ok int)",
 "create table line(doc_id int, t_id int, w decimal(12,2))",
 "create table pay(id int, doc_id int, p_at timestamp, amt decimal(12,2))",
 'create table t_log(t_id int, "at" timestamp, "old" text, "new" text)',
 'create table doc_log(doc_id int, "at" timestamp, "old" text, "new" text)',
 "insert into t values (1,'2026-06-01 08:00','2026-06-03','open',100,'EUR'),(2,'2026-06-02 09:00',null,'open',50,'EUR'),(3,null,'2026-06-04','done',70,'USD'),(4,'2026-06-05 10:00','2026-06-05','done',null,'EUR')",
 "insert into doc values (10,1,'2026-06-04 12:00','2026-06-10',300,'EUR',1),(11,2,'2026-06-06 12:00',null,90,'EUR',1),(12,null,'2026-06-07',null,10,'EUR',1),(13,4,null,'2026-06-01',40,'EUR',0),(14,1,'2026-06-09','2026-06-08',5,'EUR',1)",
 "insert into line values (10,1,2),(10,2,1),(11,2,null),(12,3,0),(14,4,1),(14,null,1)",
 "insert into pay values (20,10,'2026-06-12',300),(21,11,'2026-06-13',90),(22,99,'2026-06-14',1),(23,14,null,5)",
 "insert into t_log values (1,'2026-06-02','open','held'),(1,'2026-06-08','held','open'),(2,'2026-06-20','open','held'),(9,'2026-06-01','x','held')",
 "insert into doc_log values (10,'2026-06-11','sent','void'),(11,'2026-06-07','sent','void')",
]

class Db:
    def __init__(self, dialect):
        self.dialect, self.con = dialect, duckdb.connect()
        for s in SETUP: self.con.execute(s)
        if dialect != 'oracle': return
        self.con.execute("CREATE MACRO NUMTODSINTERVAL(n, unit) AS CASE unit WHEN 'MINUTE' THEN to_minutes(n) END")
        self.con.execute("CREATE MACRO TRUNC(moment) AS CAST(moment AS DATE)")
    async def execute_query(self, query, params=None):
        sql, values = bind_named_params(query, params, ENGINE[self.dialect])
        if self.dialect == "mysql" and values: sql = sql.replace("%s", "?").replace("%%", "%")
        if self.dialect == "oracle": import re; sql = re.sub(r":\d+", "?", sql)
        (t,) = sqlglot.transpile(sql, read=self.dialect, write="duckdb")
        cur = self.con.execute(t, values)
        names = [c[0] for c in cur.description]
        return [dict(zip(names, row)) for row in cur.fetchall()]

def definition(rng):
    objects = {"t": {"table": "t", "key": "id"}}
    if rng.random() < 0.5: objects["t"]["counts"] = [{"expr": "state <> 'void'"}]
    links, logs, stages, measures, late = {}, {}, [], {}, []
    stages.append({"id": "a", "object": "t", "kind": "milestones", "at": "a_at"})
    if rng.random() < 0.6: stages.append({"id": "b", "object": "t", "kind": "milestones", "at": "b_at"})
    use_doc = rng.random() < 0.85
    if use_doc:
        links["doc_of_t"] = {"from": "doc", "to": "t", "match": {"t_id": "id"}}
        routes = [["doc_of_t"]]
        if rng.random() < 0.6:
            through = {"table": "line", "from": {"doc_id": "id"}, "to": {"t_id": "id"}}
            if rng.random() < 0.6: through["share"] = "w"
            links["doc_lines"] = {"from": "doc", "to": "t", "through": through}
            routes = rng.choice([[["doc_lines"]], [["doc_of_t"], ["doc_lines"]], [["doc_lines"], ["doc_of_t"]]])
        objects["doc"] = {"table": "doc", "key": "id", "via": routes}
        if rng.random() < 0.5: objects["doc"]["counts"] = [{"expr": "ok = 1"}]
        stages.append({"id": "c", "object": "doc", "kind": "chain", "at": "d_at"})
        if rng.random() < 0.5:
            logs["doc_log"] = {"table": "doc_log", "of": "doc", "match": {"doc_id": "id"}, "at": "at", "old": "old", "new": "new"}
            stages.append({"id": "v", "object": "doc", "kind": "history", "log": "doc_log", "becomes": "void"})
        if rng.random() < 0.7:
            at = rng.choice([[{"object": "doc", "column": "d_at"}], [{"object": "doc", "column": "d_at"}, {"object": "t", "column": "a_at"}], [{"object": "t", "column": "b_at"}]])
            measures["billed"] = {"object": "doc", "expr": rng.choice(["total", "total * 2", "CASE WHEN total > 50 THEN total ELSE 0 END"]), "at": at}
            if rng.random() < 0.5: measures["billed"]["unit"] = "cur"
        if rng.random() < 0.6:
            links["pay_of_doc"] = {"from": "pay", "to": "doc", "match": {"doc_id": "id"}}
            if rng.random() < 0.5: links["pay_of_doc"]["share"] = "amt"
            objects["pay"] = {"table": "pay", "key": "id", "via": [["pay_of_doc", *route] for route in routes]}
            stages.append({"id": "p", "object": "pay", "kind": "chain", "at": "p_at"})
            if rng.random() < 0.6:
                measures["paid"] = {"object": "pay", "expr": "amt", "at": [{"object": "pay", "column": "p_at"}, {"object": "doc", "column": "d_at"}]}
            if rng.random() < 0.6:
                late.append({"stage": "p", "after": rng.choice([[{"object": "doc", "column": "due"}], [{"object": "doc", "column": "due"}, {"object": "t", "column": "b_at"}]])})
    if rng.random() < 0.6:
        logs["t_log"] = {"table": "t_log", "of": "t", "match": {"t_id": "id"}, "at": "at", "old": "old", "new": "new"}
        stages.append({"id": "h", "object": "t", "kind": "history", "log": "t_log", "becomes": "held"})
        if rng.random() < 0.4: late.append({"stage": "h", "after": [{"object": "t", "column": "b_at"}]})
    if rng.random() < 0.6:
        measures["amount"] = {"object": "t", "expr": "amount"}
        if rng.random() < 0.5: measures["amount"]["unit"] = "cur"
    rng.shuffle(stages)
    return {"format": "truejoin-flow/0", "name": "f", "dialect": "DIALECT", "follows": "t", "objects": objects,
            "links": links, "logs": logs, "stages": stages, "measures": measures, "late": late}

async def main(n):
    rng = random.Random(3)
    seen = Counter(); shown = 0
    for trial in range(n):
        raw = definition(rng)
        for dialect in ENGINE:
            try:
                flow = read_flow(yaml.safe_dump({**raw, "dialect": dialect}))
            except Exception as e:
                seen["refused by the model"] += 1; break
            db = Db(dialect)
            try:
                report = await FlowChecker(SqlglotFlowCheckCompiler()).check(flow, db, at=datetime(2026, 7, 1), offset_minutes=60, least=2)
                for r in report.results:
                    if "failed" in r.detail:
                        seen[dialect, "check", r.name, r.detail["failed"]] += 1
                        if shown < 6: shown += 1; print("CHECK FAILED", trial, dialect, r.name, r.subject, r.detail, "\n", yaml.safe_dump(raw)[:1500])
                ask = _Asking(SqlglotFlowCompiler().compile(flow), db, datetime(2026, 6, 1), datetime(2026, 7, 1), 30)
                await _figures(flow, ask, 1)
                seen[dialect, "ok"] += 1
            except Exception as e:
                seen[dialect, "raised", type(e).__name__] += 1
                if shown < 6:
                    shown += 1; print("RAISED", trial, dialect, type(e).__name__, str(e)[:300]); traceback.print_exc(limit=3)
                    print(yaml.safe_dump(raw)[:1500])
    for k, v in sorted(seen.items(), key=repr): print(k, v)
asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 40))
