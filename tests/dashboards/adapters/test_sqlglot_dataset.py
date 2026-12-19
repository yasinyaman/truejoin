"""A profile becomes one SELECT, and its expressions are held to a scalar over its tables."""

from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from truejoin.adapters.outbound.dashboards.profile_files import read_profile
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.domain.dashboards.profile import Profile
from truejoin.ports.dataset_sql import DatasetSqlError, TableFacts

FIXTURES = Path(__file__).parent.parent / "fixtures"
compiler = SqlglotDatasetCompiler()


def _profile(dialect="postgres", *, measure="l.amount", filters=(), joins=None, fact="order_line"):
    return Profile.model_validate(
        {
            "format": "truejoin-profile/0",
            "pattern": "transactions@0.1.0",
            "dialect": dialect,
            "fact": {"alias": "l", "table": fact},
            "joins": [
                {"alias": "h", "table": "orders", "match": {"id": "l.order_id"}, "type": "inner"}
            ]
            if joins is None
            else joins,
            "filters": [{"expr": f} for f in filters],
            "roles": {
                "row_id": {"expr": "l.id"},
                "date": {"expr": "h.ordered_on"},
                "measure_1": {"expr": measure},
            },
        }
    )


def _one_line(sql: str) -> str:
    return " ".join(sql.split())


class TestTheSelectItWrites:
    @pytest.mark.parametrize(
        ("dialect", "expected"),
        [
            (
                "postgres",
                'SELECT l.id AS "row_id", h.ordered_on AS "date", l.amount AS "measure_1" '
                'FROM "order_line" AS l INNER JOIN "orders" AS h ON h."id" = l."order_id" '
                "WHERE ( h.state = 'done' )",
            ),
            (
                "mysql",
                "SELECT l.id AS `row_id`, h.ordered_on AS `date`, l.amount AS `measure_1` "
                "FROM `order_line` AS l INNER JOIN `orders` AS h ON h.`id` = l.`order_id` "
                "WHERE ( h.state = 'done' )",
            ),
            (
                "tsql",
                "SELECT l.id AS [row_id], h.ordered_on AS [date], l.amount AS [measure_1] "
                "FROM [order_line] AS l INNER JOIN [orders] AS h ON h.[id] = l.[order_id] "
                "WHERE ( h.state = 'done' )",
            ),
            (
                "oracle",
                'SELECT l.id AS "row_id", h.ordered_on AS "date", l.amount AS "measure_1" '
                'FROM "order_line" l INNER JOIN "orders" h ON h."id" = l."order_id" '
                "WHERE ( h.state = 'done' )",
            ),
        ],
    )
    def test_each_dialect_quotes_its_own_way(self, dialect, expected):
        compiled = compiler.compile(_profile(dialect, filters=["h.state = 'done'"]))
        assert _one_line(compiled.sql) == expected
        assert compiled.columns == ("row_id", "date", "measure_1")

    def test_a_table_with_a_space_or_a_quote_in_its_name_is_quoted(self):
        sql = compiler.compile(_profile("mysql", fact="tabSales Order Item")).sql
        assert "FROM `tabSales Order Item` AS l" in sql
        hostile = compiler.compile(_profile("postgres", fact='x"; DROP TABLE users; --')).sql
        assert 'FROM "x""; DROP TABLE users; --" AS l' in hostile

    def test_an_alias_is_not_quoted_so_it_folds_as_the_expressions_do(self):
        # Oracle folds `l.id` to L.ID: a quoted "l" in FROM would be another name.
        sql = compiler.compile(_profile("oracle")).sql
        assert '"order_line" l' in sql and '"l"' not in sql

    def test_the_author_s_own_quoting_inside_an_expression_is_kept(self):
        sql = compiler.compile(_profile("oracle", measure='l."Net Amount" * 2')).sql
        assert 'l."Net Amount" * 2 AS "measure_1"' in sql
        assert "l.amount" in compiler.compile(_profile("oracle")).sql  # not quoted for them

    def test_several_conditions_are_each_in_their_own_brackets(self):
        sql = _one_line(compiler.compile(_profile(filters=["l.a = 1 OR l.b = 2", "l.c = 3"])).sql)
        assert sql.endswith("WHERE ( l.a = 1 OR l.b = 2 ) AND ( l.c = 3 )")

    def test_a_comment_in_an_expression_does_not_reach_the_sql(self):
        sql = compiler.compile(_profile(measure="l.amount /* x */ -- y")).sql
        assert "/*" not in sql and "--" not in sql

    def test_truncating_a_date_is_allowed_where_the_engine_spells_it_trunc(self):
        # sqlglot has no type for Oracle's TRUNC(date): it is allowed there by name.
        assert (
            "TRUNC(h.ordered_on)"
            in compiler.compile(_profile("oracle", measure="TRUNC(h.ordered_on)")).sql
        )
        assert "TRUNC(l.amount)" in compiler.compile(_profile(measure="TRUNC(l.amount)")).sql

    def test_a_left_join_is_written_as_one(self):
        joins = [{"alias": "h", "table": "orders", "match": {"id": "l.order_id"}}]
        assert "LEFT JOIN" in compiler.compile(_profile(joins=joins)).sql


class TestTheHandWrittenProfiles:
    """The two definitions measured against the products' own reports (GUNLUK.md)."""

    @pytest.mark.parametrize("name", ["odoo", "erpnext"])
    def test_they_compile(self, name):
        profile = read_profile((FIXTURES / name / "profile.yaml").read_text(encoding="utf-8"))
        compiled = compiler.compile(profile)
        assert compiled.columns == tuple(profile.roles)
        assert compiled.sql.count(" JOIN ") == len(profile.joins)

    def test_the_json_name_and_the_rate_survive_unchanged(self):
        profile = read_profile((FIXTURES / "odoo" / "profile.yaml").read_text(encoding="utf-8"))
        sql = compiler.compile(profile).sql
        assert "l.price_subtotal / COALESCE(NULLIF(s.currency_rate, 0), 1)" in sql
        assert "COALESCE(t.name ->> 'tr_TR', t.name ->> 'en_US')" in sql


ATTACKS = [
    # reads a file, a table or the network through an ordinary-looking call
    ("postgres", "pg_read_file('/etc/passwd')", "function pg_read_file"),
    (
        "postgres",
        "query_to_xml('select * from res_users', true, true, '')",
        "function query_to_xml",
    ),
    ("postgres", "dblink('host=x', 'select 1')", "function dblink"),
    ("postgres", "lo_import('/etc/passwd')", "function lo_import"),
    ("postgres", "pg_ls_dir('.')", "function pg_ls_dir"),
    ("postgres", "set_config('role', 'postgres', false)", "function set_config"),
    ("postgres", "current_setting('server_version')", "function current_setting"),
    ("postgres", "pg_sleep(10)", "function pg_sleep"),
    ("postgres", "version()", "CurrentVersion"),
    ("mysql", "LOAD_FILE('/etc/passwd')", "function LOAD_FILE"),
    ("mysql", "SLEEP(5)", "function SLEEP"),
    ("mysql", "BENCHMARK(1000000, MD5('a'))", "function BENCHMARK"),
    ("mysql", "@@version", "SessionParameter"),
    ("mysql", "USER()", "function USER"),
    ("tsql", "OPENROWSET('SQLNCLI', 'x', 'select 1')", "function OPENROWSET"),
    ("tsql", "@@VERSION", "Parameter"),
    ("tsql", "SUSER_NAME()", "CurrentUser"),
    ("tsql", "HOST_NAME()", "function HOST_NAME"),
    ("oracle", "UTL_HTTP.REQUEST('http://x/')", "not allowed|function"),
    ("oracle", "DBMS_XMLGEN.GETXML('select * from t')", "not allowed|function"),
    ("oracle", "SYS_CONTEXT('USERENV', 'SESSION_USER')", "function SYS_CONTEXT"),
    ("oracle", "USER", "must be alias.column"),
    # more than a scalar
    ("postgres", "(SELECT password FROM res_users LIMIT 1)", "a subquery or a table"),
    ("postgres", "l.id IN (SELECT id FROM res_users)", "a subquery or a table"),
    ("postgres", "EXISTS (SELECT 1 FROM res_users)", "not allowed"),
    ("postgres", "SUM(l.amount)", "an aggregate or a window"),
    ("postgres", "ROW_NUMBER() OVER ()", "an aggregate or a window"),
    ("postgres", "l.id; DROP TABLE users", "one expression, not 2 statements"),
    ("mysql", "l.x INTO OUTFILE '/tmp/x'", "does not parse"),
    ("postgres", "", "one expression|does not parse"),
    # a name that is not the profile's
    ("postgres", "amount", "must be alias.column"),
    ("postgres", "x.amount", "'x' in 'x.amount' is no alias here"),
    ("postgres", "public.l.amount", "must be alias.column"),
    ("postgres", "l.*", "not allowed|must be"),
]


class TestWhatAnExpressionMayNotBe:
    @pytest.mark.parametrize(("dialect", "expression", "said"), ATTACKS)
    def test_as_a_role(self, dialect, expression, said):
        with pytest.raises(DatasetSqlError, match=f"roles.measure_1: .*({said})"):
            compiler.compile(_profile(dialect, measure=expression or " ;"))

    @pytest.mark.parametrize(("dialect", "expression", "said"), ATTACKS[:8])
    def test_as_a_condition(self, dialect, expression, said):
        with pytest.raises(DatasetSqlError, match=r"filters\[0\]"):
            compiler.compile(_profile(dialect, filters=[f"{expression} IS NOT NULL"]))

    @pytest.mark.parametrize(("dialect", "expression", "said"), ATTACKS[:8])
    def test_nested_inside_something_allowed(self, dialect, expression, said):
        with pytest.raises(DatasetSqlError, match=said):
            compiler.compile(
                _profile(dialect, measure=f"COALESCE(l.amount, CAST({expression} AS INT))")
            )

    @given(st.text(max_size=60))
    @settings(max_examples=300, deadline=None)
    def test_whatever_the_text_it_compiles_to_a_scalar_or_is_refused(self, text):
        try:
            sql = compiler.compile(_profile(measure=text)).sql
        except (DatasetSqlError, ValueError):
            return
        # What got through is one SELECT with the one FROM and the one JOIN we wrote.
        assert sql.count("SELECT") == 1 and sql.count("FROM") <= 2  # EXTRACT(x FROM y)
        assert ";" not in sql.replace("';'", "")


class TestWithTheDatabasesSchema:
    SCHEMA = {
        "order_line": TableFacts(frozenset({"id", "order_id", "amount", "sku"}), ("id",)),
        "orders": TableFacts(frozenset({"id", "ordered_on", "state", "code"}), ("id",)),
        "price_list": TableFacts(frozenset({"region", "sku", "price"}), ("region", "sku")),
    }

    def test_a_profile_of_known_names_compiles_and_its_key_join_is_proven(self):
        assert compiler.compile(_profile(), self.SCHEMA).unproven_joins == ()

    def test_without_a_schema_no_join_is_proven(self):
        assert compiler.compile(_profile()).unproven_joins == ("h",)

    def test_a_join_on_something_other_than_the_whole_key_is_unproven(self):
        on_code = [{"alias": "h", "table": "orders", "match": {"code": "l.sku"}}]
        assert compiler.compile(_profile(joins=on_code), self.SCHEMA).unproven_joins == ("h",)
        half = [
            {"alias": "h", "table": "orders", "match": {"id": "l.order_id"}},
            {"alias": "p", "table": "price_list", "match": {"sku": "l.sku"}},
        ]
        assert compiler.compile(_profile(joins=half), self.SCHEMA).unproven_joins == ("p",)

    @pytest.mark.parametrize(
        ("change", "said"),
        [
            ({"fact": "order_lines"}, "table 'order_lines' is not in the database"),
            ({"measure": "l.amout"}, "roles.measure_1: table 'order_line' has no column 'amout'"),
            (
                {"filters": ["h.status = 'x'"]},
                r"filters\[0\]: table 'orders' has no column 'status'",
            ),
            (
                {"joins": [{"alias": "h", "table": "orders", "match": {"idd": "l.order_id"}}]},
                "joins.h.match: table 'orders' has no column 'idd'",
            ),
            (
                {"joins": [{"alias": "h", "table": "orders", "match": {"id": "l.order"}}]},
                "joins.h.match: table 'order_line' has no column 'order'",
            ),
        ],
    )
    def test_a_name_the_database_lacks_is_refused_with_its_place(self, change, said):
        with pytest.raises(DatasetSqlError, match=said):
            compiler.compile(_profile(**change), self.SCHEMA)

    def test_a_column_meets_its_name_whatever_the_case(self):
        compiler.compile(_profile("oracle", measure="l.AMOUNT"), self.SCHEMA)
