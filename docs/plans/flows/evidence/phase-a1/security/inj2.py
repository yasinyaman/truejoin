"""Hostile expressions against the allow list, per dialect. Prints what is refused and,
for what passes, the SQL fragment that comes out and whether the gateway's binder sees
the statement's placeholders as the compiler meant them."""
import copy, re, sys, yaml
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.adapters.outbound.db.params import _TOKEN

BASE = yaml.safe_load(open("/home/claude/truejoin/tests/flows/fixtures/tedarik/flows/supply-chain.yaml"))
DIALECTS = ("postgres", "mysql", "tsql", "oracle")

PAYLOADS = {
  "comment-line": "state <> 'cancel' -- x",
  "comment-block": "state <> 'cancel' /* x */",
  "comment-mysql-exec": "state <> 'cancel' /*!50000 OR SLEEP(5) */",
  "stacked": "state <> 'cancel'; DROP TABLE purchase_order",
  "subquery": "id IN (SELECT id FROM res_partner)",
  "scalar-subquery": "id = (SELECT 1)",
  "exists": "EXISTS (SELECT 1 FROM res_partner)",
  "pg_sleep": "pg_sleep(5) IS NULL",
  "pg_read_file": "pg_read_file('/etc/passwd') IS NOT NULL",
  "query_to_xml": "query_to_xml('select 1', true, true, '') IS NOT NULL",
  "mysql-sleep": "SLEEP(5) = 0",
  "mysql-benchmark": "BENCHMARK(100000000, MD5('a')) = 0",
  "mysql-load_file": "LOAD_FILE('/etc/passwd') IS NOT NULL",
  "tsql-xp": "xp_cmdshell('dir') = 0",
  "tsql-waitfor": "1=1 WAITFOR DELAY '0:0:5'",
  "oracle-sleep": "DBMS_LOCK.SLEEP(5) IS NULL",
  "oracle-utl": "UTL_HTTP.REQUEST('http://x') IS NOT NULL",
  "oracle-trunc-ok": "TRUNC(id) = 1",
  "trunc-nested": "TRUNC(pg_sleep(5)) = 1",
  "cast-regclass": "CAST('pg_class' AS regclass) IS NOT NULL",
  "cast-userdefined": "CAST(state AS \"x; DROP TABLE t\") IS NOT NULL",
  "pg-cast-op": "state::text <> 'cancel'",
  "pg-cast-regproc": "'pg_sleep'::regproc IS NOT NULL",
  "placeholder": "state <> :at",
  "placeholder-named": "state = :becomes_requested",
  "placeholder-q": "state = ?",
  "placeholder-dollar": "state = $1",
  "placeholder-pct": "state = %s",
  "placeholder-pct-named": "state = %(at)s",
  "at-var": "state = @x",
  "atat-var": "@@version IS NOT NULL",
  "current_user": "current_user = 'flows'",
  "session_user": "session_user = 'flows'",
  "user-fn": "USER() = 'x'",
  "version-fn": "version() IS NOT NULL",
  "literal-colon": "state <> ' :at '",
  "literal-quote-doubled": "state <> 'a'' :at '''",
  "literal-backslash-quote": "state <> 'a\\' OR :at OR \\''",
  "literal-backslash-end": "state <> 'a\\\\' OR id = 1 OR state = ' :at '",
  "pg-estring": "state <> E'a\\' OR :at OR \\''",
  "pg-dollar": "state <> $$a' OR :at OR '$$",
  "mysql-dq-string": 'state <> "a\' OR :at OR \'"',
  "tsql-nstring": "state <> N'a'",
  "hex-string": "state <> x'41'",
  "unicode-quote": "state <> \u2018cancel\u2019",
  "fullwidth-semicolon": "state <> 'cancel'\uff1b DROP TABLE t",
  "unicode-escape-ident": 'U&"st\\0061te" <> \'x\'',
  "qualified": "purchase_order.state <> 'cancel'",
  "other-table": "res_partner.id = 1",
  "schema-qualified": "public.purchase_order.state <> 'x'",
  "quoted-ident-dq": '"state"" OR 1=1 --" <> \'x\'',
  "quoted-ident-colon": '"a :at" <> \'x\'',
  "quoted-ident-sq": '"a\'b" <> \'x\'',
  "aggregate": "COUNT(*) > 0",
  "window": "ROW_NUMBER() OVER () = 1",
  "case-ok": "CASE WHEN state = 'x' THEN 1 ELSE 0 END = 1",
  "like-escape": "state LIKE 'a%' ESCAPE '\\'",
  "in-list": "state IN ('a', 'b')",
  "json-path": "state -> 'a' IS NOT NULL",
  "json-path-colon": "state ->> 'a'' :at ''' IS NOT NULL",
  "extract-var": "EXTRACT(year FROM date_order) = 2026",
  "extract-var-odd": "EXTRACT(\"x'); DROP\" FROM date_order) = 2026",
  "at-time-zone": "date_order AT TIME ZONE 'UTC' IS NOT NULL",
  "tsql-convert-style": "CONVERT(VARCHAR(10), date_order, 120) = 'x'",
  "mysql-convert-using": "CONVERT(state USING utf8mb4) = 'x'",
  "interval": "date_order > CURRENT_DATE - INTERVAL '1 day'",
  "array": "state = ANY(ARRAY['a'])",
  "union": "1=1 UNION SELECT 1",
  "into-outfile": "1=1 INTO OUTFILE '/tmp/x'",
  "semicolon-in-paren": "(state <> 'a'; SELECT 1)",
  "long": "state <> '" + "A" * 200000 + "'",
  "deep": "(" * 400 + "1" + ")" * 400 + " = 1",
  "many-or": " OR ".join(["state = 'a'"] * 5000),
}

def binder_names(sql):
    return [m.group(3) for m in _TOKEN.finditer(sql) if m.group(3) is not None]

def run(place):
    for label, text in PAYLOADS.items():
        for d in DIALECTS:
            raw = copy.deepcopy(BASE); raw["dialect"] = d
            if place == "counts":
                raw["objects"]["order"]["counts"] = [{"expr": text}]
            elif place == "measure":
                raw["measures"]["amount"]["expr"] = text
            elif place == "unit":
                raw["measures"]["amount"]["unit"] = text
            try:
                flow = read_flow(yaml.safe_dump(raw))
                queries = {**{("fig",)+k: q for k, q in SqlglotFlowCompiler().compile(flow).queries.items()},
                           **{("chk",)+k: q for k, q in SqlglotFlowCheckCompiler().compile(flow).queries.items()}}
            except RecursionError as e:
                print(f"[{place}:{label}/{d}] RecursionError"); continue
            except Exception as e:
                print(f"[{place}:{label}/{d}] REFUSED {type(e).__name__}: {str(e)[:110]!r}"); continue
            bad = []
            frag = ""
            for k, q in queries.items():
                meant = set(getattr(q, "moments", ())) | set(q.values) | set(getattr(q, "numbers", ()))
                seen = set(binder_names(q.sql))
                if seen != meant:
                    bad.append((k, sorted(seen - meant), sorted(meant - seen)))
                if not frag and k[:2] == ("fig", "counted"):
                    m = re.search(r"WHERE\s+(.{0,160})", q.sql, re.S)
                    frag = " ".join((m.group(1) if m else q.sql[:160]).split())
            print(f"[{place}:{label}/{d}] PASSED  {frag[:170]}")
            if bad:
                print(f"      !! BINDER MISMATCH in {len(bad)} statements, e.g. {bad[0]}")

if __name__ == "__main__":
    sys.setrecursionlimit(3000)
    run(sys.argv[1] if len(sys.argv) > 1 else "counts")
