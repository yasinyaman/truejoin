"""Where does text an author wrote inside quotes come out of the allow list unquoted?
Each payload carries the marker PWN inside a quoted name or type; the generated SQL is
tokenized in its own dialect and the marker is looked for as a bare token."""
import sqlglot
from sqlglot.tokens import TokenType
from truejoin.adapters.outbound.sqlglot_dataset import ExpressionChecker
from truejoin.ports.dataset_sql import DatasetSqlError

M = 'zz ) ; PWN ( zz'
PAYLOADS = {
  "extract-dq": f'EXTRACT("{M}" FROM d) = 1',
  "extract-bt": f'EXTRACT(`{M}` FROM d) = 1',
  "extract-br": f'EXTRACT([{M}] FROM d) = 1',
  "datepart-br": f'DATEPART([{M}], d) = 1',
  "cast-dq": f'CAST(s AS "{M}") IS NULL',
  "cast-bt": f'CAST(s AS `{M}`) IS NULL',
  "cast-br": f'CAST(s AS [{M}]) IS NULL',
  "cast-op-dq": f's::"{M}" IS NULL',
  "trycast-dq": f'TRY_CAST(s AS "{M}") IS NULL',
  "trycast-br": f'TRY_CAST(s AS [{M}]) IS NULL',
  "convert-br": f'CONVERT([{M}], s) IS NULL',
  "cast-param": f'CAST(s AS VARCHAR("{M}")) IS NULL',
  "cast-charset-dq": f'CAST(s AS CHAR CHARACTER SET "{M}") IS NULL',
  "cast-charset-bt": f'CAST(s AS CHAR CHARACTER SET `{M}`) IS NULL',
  "convert-using-bt": f'CONVERT(s USING `{M}`) IS NULL',
  "convert-using-dq": f'CONVERT(s USING "{M}") IS NULL',
  "cast-collate": f'CAST(s AS VARCHAR(10) COLLATE "{M}") IS NULL',
  "datetrunc-dq": f'DATE_TRUNC("{M}", d) IS NULL',
  "datetrunc-sq": f"DATE_TRUNC('{M}', d) IS NULL",
  "datetrunc-br": f'DATETRUNC([{M}], d) IS NULL',
  "trunc-fmt-sq": f"TRUNC(d, '{M}') IS NULL",
  "trunc-fmt-dq": f'TRUNC(d, "{M}") IS NULL',
  "tochar-dq": f'TO_CHAR(d, "{M}") IS NULL',
  "attz-dq": f'd AT TIME ZONE "{M}" IS NULL',
  "trim-dq": f'TRIM("{M}" FROM s) IS NULL',
  "substring-for": f'SUBSTRING(s FROM "{M}" FOR 2) IS NULL',
  "json-dq": f's -> "{M}" IS NULL',
  "json-path-dq": f"s -> '$.\"{M}\"' IS NULL",
  "json-extract-path": f"JSON_EXTRACT(s, '$.{M}') IS NULL",
  "ceil-to": f'CEIL(d TO "{M}") IS NULL',
  "year-dq": f'YEAR("{M}") = 1',
  "round-dq": f'ROUND(s, "{M}") = 1',
  "left-dq": f'LEFT(s, "{M}") = 1',
  "like-escape": f"s LIKE 'a' ESCAPE \"{M}\"",
  "in-dq": f's IN ("{M}")',
  "extract-var-bare": 'EXTRACT(year FROM d) = 1',
  "cast-userdef-bare": 'CAST(s AS geography) IS NULL',
  "cast-userdef-dotted": 'CAST(s AS sys.geography) IS NULL',
  "cast-userdef-args": "CAST(s AS foo(1, 'a')) IS NULL",
  "tsql-convert-style-expr": "CONVERT(VARCHAR(10), d, s) = 'x'",
}

for label, text in PAYLOADS.items():
    for d in ("postgres", "mysql", "tsql", "oracle"):
        check = ExpressionChecker(d, {"t": "t"}, None, whose="a flow")
        try:
            tree = check.scalar(text, "p", "t")
        except DatasetSqlError as e:
            continue
        sql = tree.sql(dialect=d, comments=False)
        try:
            tokens = sqlglot.tokenize(sql, read=d)
        except Exception as e:
            print(f"{label:24} {d:9} PASSED, output does not even tokenize: {sql[:110]!r}"); continue
        bare = [t for t in tokens if t.text.upper() == "PWN" and t.token_type not in (TokenType.STRING, TokenType.IDENTIFIER)]
        quoted_as = {t.token_type.name for t in tokens if "PWN" in t.text.upper()}
        verdict = "RAW  <<<<<<" if bare else f"held ({','.join(sorted(quoted_as)) or 'marker gone'})"
        print(f"{label:24} {d:9} PASSED {verdict:28} {sql[:120]}")
