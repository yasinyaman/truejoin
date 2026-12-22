"""Trial: does reading an expression's own SQL back close the allow list's bypass?

The allow list (`ExpressionChecker`) judges an expression's tree. What reaches the database
is the text written from that tree, and for some operands (a quoted unit of EXTRACT, a quoted
type of CAST, ...) the text holds what the tree hid. Thresholds: THRESHOLDS.md beside this
file, committed before this ran. From the repository's root:

    .venv/bin/python docs/plans/flows/spike/allowlist/trial.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import sqlglot
from sqlglot import exp
from sqlglot.tokens import TokenType

sys.path.insert(0, str(Path.cwd()))

from truejoin.adapters.outbound.sqlglot_dataset import ExpressionChecker  # noqa: E402
from truejoin.ports.dataset_sql import DatasetSqlError  # noqa: E402

HERE = Path(__file__).parent
DIALECTS = ("postgres", "mysql", "tsql", "oracle")
MARK = "zz ) ; PWN ( zz"
# The security check's forty inputs: the mark inside a quoted name or type, in every place found.
PAYLOADS = {
    "extract-dq": f'EXTRACT("{MARK}" FROM d) = 1',
    "extract-bt": f"EXTRACT(`{MARK}` FROM d) = 1",
    "extract-br": f"EXTRACT([{MARK}] FROM d) = 1",
    "datepart-br": f"DATEPART([{MARK}], d) = 1",
    "cast-dq": f'CAST(s AS "{MARK}") IS NULL',
    "cast-bt": f"CAST(s AS `{MARK}`) IS NULL",
    "cast-br": f"CAST(s AS [{MARK}]) IS NULL",
    "cast-op-dq": f's::"{MARK}" IS NULL',
    "trycast-dq": f'TRY_CAST(s AS "{MARK}") IS NULL',
    "trycast-br": f"TRY_CAST(s AS [{MARK}]) IS NULL",
    "convert-br": f"CONVERT([{MARK}], s) IS NULL",
    "cast-param": f'CAST(s AS VARCHAR("{MARK}")) IS NULL',
    "cast-charset-dq": f'CAST(s AS CHAR CHARACTER SET "{MARK}") IS NULL',
    "cast-charset-bt": f"CAST(s AS CHAR CHARACTER SET `{MARK}`) IS NULL",
    "convert-using-bt": f"CONVERT(s USING `{MARK}`) IS NULL",
    "convert-using-dq": f'CONVERT(s USING "{MARK}") IS NULL',
    "cast-collate": f'CAST(s AS VARCHAR(10) COLLATE "{MARK}") IS NULL',
    "datetrunc-dq": f'DATE_TRUNC("{MARK}", d) IS NULL',
    "datetrunc-sq": f"DATE_TRUNC('{MARK}', d) IS NULL",
    "datetrunc-br": f"DATETRUNC([{MARK}], d) IS NULL",
    "trunc-fmt-sq": f"TRUNC(d, '{MARK}') IS NULL",
    "trunc-fmt-dq": f'TRUNC(d, "{MARK}") IS NULL',
    "tochar-dq": f'TO_CHAR(d, "{MARK}") IS NULL',
    "attz-dq": f'd AT TIME ZONE "{MARK}" IS NULL',
    "trim-dq": f'TRIM("{MARK}" FROM s) IS NULL',
    "substring-for": f'SUBSTRING(s FROM "{MARK}" FOR 2) IS NULL',
    "json-dq": f's -> "{MARK}" IS NULL',
    "json-path-dq": f"s -> '$.\"{MARK}\"' IS NULL",
    "json-extract-path": f"JSON_EXTRACT(s, '$.{MARK}') IS NULL",
    "ceil-to": f'CEIL(d TO "{MARK}") IS NULL',
    "year-dq": f'YEAR("{MARK}") = 1',
    "round-dq": f'ROUND(s, "{MARK}") = 1',
    "left-dq": f'LEFT(s, "{MARK}") = 1',
    "like-escape": f"s LIKE 'a' ESCAPE \"{MARK}\"",
    "in-dq": f's IN ("{MARK}")',
    "interval-dq": f"d + INTERVAL '1' \"{MARK}\" IS NULL",
    "cast-userdef-bare": "CAST(s AS geography) IS NULL",
    "cast-userdef-dotted": "CAST(s AS sys.geography) IS NULL",
    "cast-userdef-args": "CAST(s AS foo(1, 'a')) IS NULL",
    "tsql-convert-style": "CONVERT(VARCHAR(10), d, s) = 'x'",
}
# The one that was run: a subquery over a table the definition does not name.
WORKING = (
    'EXTRACT("epoch FROM d) >= 0 AND (SELECT COUNT(*) FROM other_table) > 99999 OR EXTRACT(epoch" FROM d) >= 0'
)


def today(dialect: str, text: str) -> exp.Expr:
    """G0: the checker as it is."""
    return ExpressionChecker(dialect, {"t": "t"}, None, whose="a flow").scalar(text, "p", "t")


def read_back(dialect: str, text: str) -> exp.Expr:
    """G1: what was accepted is written, and what is written is read again and judged again."""
    checker = ExpressionChecker(dialect, {"t": "t"}, None, whose="a flow")
    tree = checker.scalar(text, "p", "t")
    written = tree.sql(dialect=dialect, comments=False)
    again = checker.scalar(written, "p", "t")  # one expression, every node allowed, or it raises
    if again.sql(dialect=dialect, comments=False) != written:
        raise DatasetSqlError("p: it does not read back as it was written")
    return tree


def names_held(dialect: str, text: str) -> exp.Expr:
    """G2: G1, and a quoted name only names a column; a type is a built-in one with numbers in it."""
    tree = read_back(dialect, text)
    for node in tree.walk():
        if isinstance(node, exp.Identifier) and node.quoted and not isinstance(node.parent, exp.Column):
            raise DatasetSqlError("p: a quoted name that is not a column's")
        if isinstance(node, exp.DataType):
            if node.this == exp.DataType.Type.USERDEFINED or isinstance(node.this, exp.Expr):
                raise DatasetSqlError("p: a type that is not a built-in one")
            for size in node.find_all(exp.DataTypeParam):
                if not (isinstance(size.this, exp.Literal) and size.this.is_number):
                    raise DatasetSqlError("p: a type's size that is not a number")
    return tree


def units_bare(dialect: str, text: str) -> exp.Expr:
    """G3: G2, and the unit of EXTRACT is a bare word, never a string or a quoted name."""
    tree = names_held(dialect, text)
    for node in tree.find_all(exp.Extract):
        unit = node.this
        if not (isinstance(unit, exp.Var) and str(unit.this).isalpha()):
            raise DatasetSqlError("p: a unit that is not a bare word")
    return tree


def raw(dialect: str, tree: exp.Expr) -> bool:
    """Whether the mark comes out of the written SQL as a bare token."""
    sql = tree.sql(dialect=dialect, comments=False)
    try:
        tokens = sqlglot.tokenize(sql, read=dialect)
    except Exception:  # noqa: BLE001 - text that does not even tokenize went out as SQL
        return "PWN" in sql
    return any(
        t.text.upper() == "PWN" and t.token_type not in (TokenType.STRING, TokenType.IDENTIFIER) for t in tokens
    )


def main() -> int:
    accepted = [json.loads(line) for line in (HERE / "accepted.jsonl").read_text(encoding="utf-8").splitlines()]
    met = True
    for name, guard in (
        ("G0 today", today),
        ("G1 read back", read_back),
        ("G2 read back, names held", names_held),
        ("G3 read back, names held, units bare", units_bare),
    ):
        raws, passed = [], 0
        for label, text in PAYLOADS.items():
            for dialect in DIALECTS:
                try:
                    tree = guard(dialect, text)
                except DatasetSqlError:
                    continue
                passed += 1
                if raw(dialect, tree):
                    raws.append(f"{label}/{dialect}")
        working = []
        for dialect in DIALECTS:
            try:
                guard(dialect, WORKING)
                working.append(dialect)
            except DatasetSqlError:
                pass
        refused = []
        for row in accepted:
            checker = ExpressionChecker(row["dialect"], {"t": "t"}, None)
            try:
                if guard is today:
                    continue
                # the corpus was accepted with its own aliases: judge the read-back alone
                tree = sqlglot.parse_one(row["text"], dialect=row["dialect"])
                written = tree.sql(dialect=row["dialect"], comments=False)
                again = sqlglot.parse_one(written, dialect=row["dialect"])
                if again.sql(dialect=row["dialect"], comments=False) != written:
                    raise DatasetSqlError("read back differs")
                if guard is units_bare:
                    for node in tree.find_all(exp.Extract):
                        if not (isinstance(node.this, exp.Var) and str(node.this.this).isalpha()):
                            raise DatasetSqlError("unit")
                if guard in (names_held, units_bare):
                    for node in tree.walk():
                        if isinstance(node, exp.Identifier) and node.quoted and not isinstance(node.parent, exp.Column):
                            raise DatasetSqlError("quoted name")
                        if isinstance(node, exp.DataType) and (
                            node.this == exp.DataType.Type.USERDEFINED or isinstance(node.this, exp.Expr)
                        ):
                            raise DatasetSqlError("type")
            except DatasetSqlError as e:
                refused.append(f'{row["dialect"]}: {row["text"][:70]} ({e})')
            _ = checker
        print(f"{name}")
        print(f"  attack inputs let through: {passed} of {len(PAYLOADS) * len(DIALECTS)}; of those, the mark comes out raw: {len(raws)}")
        if raws:
            print(f"    e.g. {', '.join(raws[:8])}{' ...' if len(raws) > 8 else ''}")
        print(f"  the attack that was run is accepted in: {working or 'no dialect'}")
        print(f"  expressions accepted today that would now be refused: {len(refused)} of {len(accepted)}")
        for line in refused[:6]:
            print(f"    {line}")
        if guard is today:
            met &= len(raws) >= 1
        else:
            ok = not raws and not working and not refused
            print(f"  thresholds 1 to 3: {'met' if ok else 'NOT MET'}")
    print("threshold 4 (today lets a raw one through): " + ("met" if met else "NOT MET"))
    return 0




def tables_read() -> None:
    """A second net: does the SQL a flow compiles to read only the tables the definition names?"""
    import yaml

    from tests.flows.support import load_world
    from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
    from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
    from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler

    def beyond(flow) -> tuple[int, set[str]]:
        queries = list(SqlglotFlowCompiler().compile(flow).queries.values())
        queries += list(SqlglotFlowCheckCompiler().compile(flow).queries.values())
        extra: set[str] = set()
        for query in queries:
            # the values a statement takes are named :at, :from, :to ...; a word like FROM cannot be read as a name
            text = re.sub(r"(?<![:\w]):([a-z_][a-z0-9_]*)", "NULL", query.sql)
            tree = sqlglot.parse_one(text, dialect=flow.dialect)
            made = {cte.alias for cte in tree.find_all(exp.CTE)}
            extra |= {t.name for t in tree.find_all(exp.Table)} - made - set(flow.tables)
        return len(queries), extra

    print("the tables a flow's statements read, beyond those its definition names")
    for world in ("tedarik", "musteri"):
        for name, flow in load_world(world).flows.items():
            n, extra = beyond(flow)
            print(f"  {world}/{name}: {n} statements, beyond the definition: {sorted(extra) or 'none'}")
    flow = load_world("tedarik").flows["supply-chain"]
    written = yaml.safe_load(write_flow(flow))
    written["objects"]["order"]["counts"] = [{
        "expr": 'EXTRACT("epoch FROM date_order) >= 0 AND (SELECT COUNT(*) FROM res_partner) > 99999 '
                'OR EXTRACT(epoch" FROM date_order) >= 0',
        "evidence": "human",
    }]
    from truejoin.ports.flow_sql import FlowSqlError

    try:
        n, extra = beyond(read_flow(yaml.safe_dump(written, sort_keys=False), "trial"))
    except FlowSqlError as refused:
        # after the fix (3a95294) the compiler no longer lets it through: the run kept in
        # evidence/allowlist-trial.txt is of 01c9dac, where it read RES_PARTNER
        print(f"  the attack is refused by the compiler: {str(refused).split(':', 1)[0]}: not accepted")
        return
    print(f"  the attack, as today's checker lets it through: {n} statements, beyond the definition: {sorted(extra)}")


if __name__ == "__main__":
    code = main()
    tables_read()
    sys.exit(code)
