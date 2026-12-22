"""What the allow list judges is what is written.

The parser keeps a quoted unit, type or character set as one node, and the writer puts it
out bare: a tree of allowed nodes could be written as SQL that is none of them. The attack
inputs are the trial's (docs/plans/flows/spike/allowlist/) and a few found while the fix was
written. An operand added to the allow list that takes a name gets an input here.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import sqlglot
from sqlglot import exp
from sqlglot.tokens import TokenType

from tests.dashboards.adapters.test_sqlglot_dataset import _profile
from tests.dashboards.support import DuckDbSpeaking, load_world
from tests.dashboards.test_checker import changed
from truejoin.adapters.outbound import sqlglot_dataset
from truejoin.adapters.outbound.sqlglot_dataset import ExpressionChecker, SqlglotDatasetCompiler
from truejoin.application.dashboards.checker import ProfileChecker
from truejoin.ports.dataset_sql import DatasetSqlError

DIALECTS = ("postgres", "mysql", "tsql", "oracle")
MARK = "zz ) ; PWN ( zz"
#: The mark in every place an expression takes a name, a type, a word or a string.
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
#: Three more ways the same thing came out raw, not among the trial's forty.
MORE = {
    # A plain string: T-SQL's writer takes its quotes off.
    "tsql-datetrunc-sq": f"DATETRUNC('{MARK}', d) IS NULL",
    # What a size is counted in, after the number.
    "cast-size-word": f'CAST(s AS VARCHAR(10 "{MARK}")) IS NULL',
    "try-convert-br": f"TRY_CONVERT([{MARK}], s) IS NULL",
}


def smuggling(what: str, column: str = "d") -> str:
    """A condition of allowed nodes that is written as one with ``what`` in it."""
    return f'EXTRACT("epoch FROM {column}) >= 0 AND {what} OR EXTRACT(epoch" FROM {column}) >= 0'


#: The one that ran: a subquery over a table no definition names.
WORKING = smuggling("(SELECT COUNT(*) FROM res_users) > 99999")


def held(dialect: str, text: str) -> exp.Expr:
    return ExpressionChecker(dialect, {"t": "t"}, None).scalar(text, "p", "t")


def comes_out_raw(dialect: str, text: str) -> bool:
    """Whether the mark is accepted and is a bare token of the SQL written."""
    try:
        sql = held(dialect, text).sql(dialect=dialect, comments=False)
    except DatasetSqlError:
        return False
    try:
        tokens = sqlglot.tokenize(sql, read=dialect)
    except Exception:  # text that does not even tokenize went out as SQL
        return "PWN" in sql
    return any(
        token.text.upper() == "PWN"
        and token.token_type not in (TokenType.STRING, TokenType.IDENTIFIER)
        for token in tokens
    )


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", [*PAYLOADS, *MORE])
def test_no_operand_comes_out_as_sql(name, dialect) -> None:
    assert not comes_out_raw(dialect, (PAYLOADS | MORE)[name])


@pytest.mark.parametrize("dialect", DIALECTS)
def test_the_attack_that_ran_is_refused(dialect) -> None:
    with pytest.raises(DatasetSqlError, match="must be a bare word"):
        held(dialect, WORKING)


# -- every place a profile takes an expression -----------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("place", ["roles.measure_1", "filters[0]", "extra.unit"])
def test_it_is_refused_wherever_a_profile_takes_one(place, dialect) -> None:
    attack = smuggling("(SELECT COUNT(*) FROM res_users) > 99999", "l.d")
    given = {"roles.measure_1": {"measure": attack}, "filters[0]": {"filters": [attack]}}
    extra = {"unit": attack} if place == "extra.unit" else None
    with pytest.raises(DatasetSqlError) as refused:
        SqlglotDatasetCompiler().compile(_profile(dialect, **given.get(place, {})), extra=extra)
    assert str(refused.value).startswith(f"{place}: ")
    assert "must be a bare word" in str(refused.value)


@pytest.mark.parametrize(
    "path",
    ["roles__measure_1__expr", "roles__measure_1__unit", "filters__0__expr", "header__total"],
)
async def test_a_profiles_checks_ask_nothing_of_it(path) -> None:
    # The unit and the document's total reach the compiler from the checks alone.
    world = load_world("odoo")
    alias = world.profile.header.alias if path == "header__total" else world.profile.fact.alias
    attack = smuggling("(SELECT COUNT(*) FROM res_users) > 99999", f"{alias}.id")
    database = DuckDbSpeaking.holding(world)
    with pytest.raises(DatasetSqlError, match="must be a bare word"):
        await ProfileChecker(SqlglotDatasetCompiler()).check(
            changed(world.profile, **{path: attack}), database
        )
    assert not [sql for sql in database.asked if "res_users" in sql.lower()]


# -- each rule -------------------------------------------------------------------------

RULES = [
    # a quoted name only names a column
    ("postgres", 'CAST(s AS VARCHAR(10) COLLATE "C")', "'\"C\"' is a quoted name, which only"),
    # a name with no quotes is one word: an engine may read a control character as a space
    ("tsql", "d\x01UNION\x01SELECT\x01p\x01FROM\x01res_users", "is a name only in quotes"),
    ("oracle", "d\u200bb", "is a name only in quotes"),
    # a type is built in, and its size a number
    ("postgres", "CAST(s AS citext)", "'citext' is not a built-in type"),
    ("tsql", "CAST(s AS dbo.code)", "'dbo.code' is not a built-in type"),
    ("mysql", "CAST(s AS ENUM('a', 'b'))", "is not a built-in type"),
    ("mysql", "CAST(s AS CHAR CHARACTER SET 'latin 1')", "is not a built-in type"),
    ("postgres", 'CAST(s AS VARCHAR("n"))', "a type's size is a number, not 'N'"),
    # a unit is a bare word
    ("postgres", "EXTRACT('epoch' FROM d)", "''epoch'' must be a bare word"),
    ("postgres", "DATE_TRUNC('month x', d)", "'MONTH X' must be a bare word"),
    ("mysql", "CONVERT(s USING `utf8 x`)", "is not a built-in type"),
    ("oracle", 'CAST(s AS VARCHAR2(10 "a b"))', "'a b' must be a bare word"),
    # what is written is read again: the writer of one dialect may say it with other nodes
    ("tsql", "CURRENT_DATE", "read back from its SQL: CurrentTimestamp is not allowed"),
    ("mysql", "CAST(s AS NVARCHAR(10))", "as SQL it reads back as something else"),
]


@pytest.mark.parametrize(("dialect", "expression", "said"), RULES)
def test_each_rule_says_what_it_refused(dialect, expression, said) -> None:
    with pytest.raises(DatasetSqlError) as refused:
        held(dialect, expression)
    assert str(refused.value).startswith("p: ") and said in str(refused.value)


@pytest.mark.parametrize("dialect", DIALECTS)
def test_reading_it_back_is_enough_to_let_nothing_out_raw(dialect, monkeypatch) -> None:
    # The rules on operands name the ones known today; reading back is for the next one.
    for rule in ("_name", "_type", "_word"):
        monkeypatch.setattr(ExpressionChecker, rule, lambda *_: None, raising=False)
    raw = [name for name, text in (PAYLOADS | MORE).items() if comes_out_raw(dialect, text)]
    assert raw == []


@pytest.mark.parametrize(
    ("dialect", "expression", "written"),
    [
        ("mysql", "EXTRACT(YEAR_MONTH FROM d)", "EXTRACT(YEAR_MONTH FROM d)"),
        ("tsql", "DATEPART(iso_week, d)", "DATEPART(ISO_WEEK, d)"),
        ("tsql", "DATETRUNC(month, d)", "DATETRUNC(MONTH, d)"),
        ("oracle", "TRUNC(d, 'MM')", "TRUNC(d, 'MM')"),
        ("oracle", "CAST(s AS VARCHAR2(10 CHAR))", "CAST(s AS VARCHAR2(10 CHAR))"),
        ("mysql", "CONVERT(s USING utf8mb4)", "CAST(s AS CHAR CHARACTER SET utf8mb4)"),
        ("postgres", "s::int[]", "CAST(s AS INT[])"),
        ("postgres", '"ürün adı" || \'"a" ; b\'', '"ürün adı" || \'"a" ; b\''),
        ("tsql", "ürün$1 + [a]]b]", "ürün$1 + [a]]b]"),
    ],
)
def test_an_ordinary_operand_is_written_as_before(dialect, expression, written) -> None:
    assert held(dialect, expression).sql(dialect=dialect) == written


# -- MAX, the one size that is a word --------------------------------------------------


@pytest.mark.parametrize(
    ("expression", "written"),
    [
        ("CAST(s AS VARCHAR(MAX))", "CAST(s AS VARCHAR(MAX))"),
        ("CAST(s AS NVARCHAR(max))", "CAST(s AS NVARCHAR(MAX))"),
        ("CAST(s AS VARBINARY(MAX))", "CAST(s AS VARBINARY(MAX))"),
        # sqlglot has one type for the two, and writes it so for T-SQL.
        ("CAST(s AS TEXT)", "CAST(s AS VARCHAR(MAX))"),
        ("TRY_CONVERT(NVARCHAR( /* all */ MAX ), s)", "TRY_CONVERT(NVARCHAR(MAX), s)"),
        # A column may be called that, quoted or not.
        (
            "CONCAT([MAX], (MAX), CAST([MAX] AS VARCHAR(MAX)))",
            "CONCAT([MAX], (MAX), CAST([MAX] AS VARCHAR(MAX)))",
        ),
    ],
)
def test_sql_server_takes_max_for_a_size(expression, written) -> None:
    assert held("tsql", expression).sql(dialect="tsql") == written
    assert held("tsql", written).sql(dialect="tsql") == written


def test_a_dataset_with_max_in_it_passes_the_net() -> None:
    sql = SqlglotDatasetCompiler().compile(_profile("tsql", measure="CAST(l.a AS TEXT)")).sql
    assert "CAST(l.a AS VARCHAR(MAX)) AS [measure_1]" in sql


SUBQUERY = "(SELECT COUNT(*) FROM res_users)"
NOT_MAX = [
    # quoted: the parser keeps no trace of the quotes, so the text is asked
    'CAST(s AS VARCHAR("MAX"))',
    'CAST(s AS VARCHAR("max"))',
    "CAST(s AS VARCHAR([MAX]))",
    "CAST(s AS [VARCHAR]([MAX]))",
    "CAST(s AS VARCHAR('MAX'))",
    "TRY_CONVERT(VARBINARY([MAX]), s)",
    "CAST(a AS VARCHAR(MAX)) + CAST(s AS VARCHAR([MAX]))",
    "CONCAT(MAX, (MAX), CAST(s AS VARCHAR([MAX])))",
    # another word, or not alone
    "CAST(s AS VARCHAR(MIN))",
    "CAST(s AS VARCHAR(MAXX))",
    "CAST(s AS VARCHAR(MAX, 1))",
    "CAST(s AS VARCHAR(1, MAX))",
    "CAST(s AS VARCHAR(MAX, MAX))",
    "CAST(s AS VARCHAR(MAX CHAR))",
    "CAST(s AS VARCHAR(MAX MAX))",
    'CAST(s AS VARCHAR(MAX "x y"))',
    "CAST(s AS VARCHAR(MAX + 1))",
    "CAST(s AS VARCHAR(MAX(1)))",
    # a type SQL Server has no MAX of
    "CAST(s AS DECIMAL(MAX))",
    "CAST(s AS CHAR(MAX))",
    # SQL shaped around it
    f'CAST(s AS VARCHAR("MAX)) = {SUBQUERY} OR s = CAST(s AS VARCHAR(MAX")) IS NULL',
    f"CAST(s AS VARCHAR([MAX)) = {SUBQUERY} OR s = CAST(s AS VARCHAR(MAX])) IS NULL",
    f"CAST(s AS VARCHAR(MAX [) = {SUBQUERY}])) IS NULL",
    f'CAST(s AS VARCHAR(MAX, "MAX)) = {SUBQUERY} --")) IS NULL',
    f"CAST(s AS VARCHAR(MAX)) = {SUBQUERY}",
    f"CAST(s AS VARCHAR({SUBQUERY}))",
    "CAST(s AS VARCHAR(MAX)); DROP TABLE res_users",
]


@pytest.mark.parametrize("expression", NOT_MAX)
def test_nothing_else_is_taken_for_it(expression) -> None:
    with pytest.raises(DatasetSqlError):
        held("tsql", expression)


@pytest.mark.parametrize("size", ["VARCHAR(MIN)", "DECIMAL(MAX)", "CHAR(MAX)"])
def test_another_word_or_type_is_refused_before_its_quotes_are_looked_for(size) -> None:
    with pytest.raises(DatasetSqlError, match="a type's size is a number, not"):
        held("tsql", f"CAST(s AS {size})")


@pytest.mark.parametrize("dialect", ["postgres", "mysql", "oracle"])
@pytest.mark.parametrize("kind", ["VARCHAR", "NVARCHAR", "VARBINARY"])
def test_no_other_engine_takes_max(kind, dialect) -> None:
    with pytest.raises(DatasetSqlError, match="a type's size is a number"):
        held(dialect, f"CAST(s AS {kind}(MAX))")


# -- what was accepted -----------------------------------------------------------------

#: Every distinct expression the dashboards, flows and bench tests had the allow list accept
#: on `main` at 654c75d, recorded for the trial: a copy of
#: docs/plans/flows/spike/allowlist/accepted.jsonl. ``own`` is a flow's, with no alias.
ACCEPTED = [
    json.loads(line)
    for line in (Path(__file__).parent.parent / "fixtures" / "allow_list" / "accepted.jsonl")
    .read_text(encoding="utf-8")
    .splitlines()
]


def test_everything_accepted_before_still_is_and_reads_the_same() -> None:
    assert len(ACCEPTED) == 338
    for row in ACCEPTED:
        dialect = row["dialect"]
        tree = sqlglot.parse_one(row["text"], dialect=dialect)
        aliases = {column.table for column in tree.find_all(exp.Column)} - {""}
        checker = ExpressionChecker(dialect, {name: name for name in aliases | {"t"}}, None)
        got = checker.scalar(row["text"], "p", "t" if row["own"] else None)
        for pretty in (True, False):
            assert got.sql(dialect=dialect, pretty=pretty, comments=False) == tree.sql(
                dialect=dialect, pretty=pretty, comments=False
            ), row


# -- the second net --------------------------------------------------------------------


@pytest.fixture
def blind(monkeypatch) -> None:
    """The allow list lets everything through, so only the net is left."""
    monkeypatch.setattr(ExpressionChecker, "_allowed", lambda *_: None)
    monkeypatch.setattr(ExpressionChecker, "_read_back", lambda _, tree, *__: tree, raising=False)


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("place", ["measure", "filters"])
def test_a_dataset_that_reads_another_table_is_not_handed_out(place, dialect, blind) -> None:
    beyond = "(SELECT COUNT(*) FROM res_users) > 0"
    given = {"measure": beyond} if place == "measure" else {"filters": [beyond]}
    with pytest.raises(DatasetSqlError, match="other than the definition's own tables") as refused:
        SqlglotDatasetCompiler().compile(_profile(dialect, **given))
    assert "SELECT" not in str(refused.value) and "res_users" not in str(refused.value)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1 FROM users",
        'SELECT 1 FROM "Things"',
        "SELECT 1 FROM other.things",
        "SELECT 1 FROM things, users",
        "SELECT 1 FROM things LEFT JOIN users ON TRUE",
        "SELECT 1 FROM things UNION ALL SELECT 1 FROM users",
        "SELECT (SELECT 1 FROM users) FROM things",
        "SELECT 1 FROM generate_series(1, 2)",
        "SELECT 1 FROM pg_read_file('x')",
        "SELECT 1 FROM UNNEST(ARRAY[1]) AS u",
        "SELECT 1 FROM things, LATERAL f(1) AS u",
        "WITH things AS (SELECT 1) SELECT 1 FROM things",
        "SELECT 1 FROM step",
        "SELECT 1 FROM things; SELECT 1 FROM things",
        "DELETE FROM things",
        "SELECT 1 FROM things WHERE (",
        "",
    ],
)
def test_the_net_takes_one_query_over_the_tables_it_is_given(sql) -> None:
    with pytest.raises(DatasetSqlError) as refused:
        sqlglot_dataset.reads_only(sql, "postgres", ["things"])
    assert "users" not in str(refused.value)
    assert refused.value.__cause__ is refused.value.__context__ is None


def test_the_net_knows_a_statements_own_steps() -> None:
    sql = 'WITH step AS (SELECT 1 FROM "things") SELECT 1 FROM step, (SELECT 1 FROM "things") AS q'
    sqlglot_dataset.reads_only(sql, "postgres", ["things"], ["step"])
