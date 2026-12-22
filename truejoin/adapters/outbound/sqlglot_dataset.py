"""A profile written as one SELECT of its source database's dialect.

Every expression of a profile is parsed and held to an **allow list**: the
node types a scalar over the profile's own tables is made of. A deny list was
tried first and is not enough: `pg_read_file('/etc/passwd')`,
`query_to_xml('select * from users', ...)`, `LOAD_FILE(...)`,
`UTL_HTTP.REQUEST(...)` all parse as an ordinary function call, with no
subquery or table in sight. What is not on the list is refused by name.

Identifiers inside an expression keep the quoting their author gave them
(Oracle folds an unquoted name, so quoting one would change which column it
is). Table names and the join columns come from the profile as the catalog
spells them and are always quoted, as are the output columns.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

import sqlglot
from sqlglot import exp

from truejoin.domain.dashboards.profile import Join, Profile
from truejoin.ports.dataset_sql import CompiledDataset, DatasetSqlError, TableFacts

#: What a scalar expression over a profile's tables may be made of. A type is
#: allowed by being here, not by descending from something that is.
_ALLOWED: frozenset[type[exp.Expr]] = frozenset(
    {
        # names and values
        exp.Column, exp.Identifier, exp.Literal, exp.Null, exp.Boolean, exp.Paren, exp.Var,
        # arithmetic
        exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod, exp.Neg,
        # comparison and logic
        exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Is, exp.Not, exp.And, exp.Or,
        exp.In, exp.Between, exp.Like, exp.ILike, exp.NullSafeEQ, exp.NullSafeNEQ,
        # choice and nulls
        exp.Case, exp.If, exp.Coalesce, exp.Nullif, exp.Greatest, exp.Least,
        # types
        exp.Cast, exp.TryCast, exp.Convert, exp.DataType, exp.DataTypeParam,
        # numbers
        exp.Round, exp.Abs, exp.Floor, exp.Ceil, exp.Trunc,
        # text
        exp.Concat, exp.DPipe, exp.Upper, exp.Lower, exp.Trim, exp.Substring, exp.Length,
        exp.Left, exp.Right, exp.ToChar,
        # dates
        exp.Extract, exp.TimestampTrunc, exp.DateTrunc, exp.AtTimeZone, exp.TsOrDsToDate,
        exp.Year, exp.Month, exp.Day, exp.CurrentDate,
        # a value inside a JSON column (a name kept per language)
        exp.JSONExtract, exp.JSONExtractScalar, exp.JSONBExtract, exp.JSONBExtractScalar,
        exp.JSONPath, exp.JSONPathKey, exp.JSONPathRoot,
    }
)  # fmt: skip

#: Functions sqlglot has no type for, allowed by name where the dialect has them.
_ALLOWED_FUNCTIONS: dict[str, frozenset[str]] = {
    "oracle": frozenset({"TRUNC"}),
}


_EXTRA_NAME = re.compile(r"[a-z][a-z0-9_]{0,40}")


class SqlglotDatasetCompiler:
    """Implements :class:`truejoin.ports.dataset_sql.DatasetSqlCompiler`."""

    def compile(
        self,
        profile: Profile,
        schema: Mapping[str, TableFacts] | None = None,
        *,
        extra: Mapping[str, str] | None = None,
        filtered: bool = True,
    ) -> CompiledDataset:
        """Write ``profile`` as a SELECT in its own dialect."""
        tables = {profile.fact.alias: profile.fact.table}
        tables.update({join.alias: join.table for join in profile.joins})
        check = ExpressionChecker(profile.dialect, tables, schema)

        columns = {name: (role.expr, f"roles.{name}") for name, role in profile.roles.items()}
        for name, text in (extra or {}).items():
            if not _EXTRA_NAME.fullmatch(name) or name in columns:
                raise DatasetSqlError(f"extra.{name}: not a free column name")
            columns[name] = (text, f"extra.{name}")

        query = exp.select(
            *(
                exp.alias_(check.scalar(text, place), quoted(name))
                for name, (text, place) in columns.items()
            )
        ).from_(table_as(profile.fact.table, profile.fact.alias))
        for join in profile.joins:
            query = query.join(
                table_as(join.table, join.alias),
                on=exp.and_(*check.join_conditions(join)),
                join_type=join.type,
            )
        conditions = [
            exp.paren(check.scalar(row_filter.expr, f"filters[{index}]"))
            for index, row_filter in enumerate(profile.filters)
        ]
        if conditions and filtered:
            query = query.where(exp.and_(*conditions))

        return CompiledDataset(
            sql=query.sql(dialect=profile.dialect, pretty=True, comments=False),
            columns=tuple(columns),
            unproven_joins=tuple(j.alias for j in profile.joins if not check.reaches_one_row(j)),
            touched={table: frozenset(columns) for table, columns in check.touched.items()},
        )


def quoted(name: str) -> exp.Identifier:
    return exp.to_identifier(name, quoted=True)


def bare_alias(alias: str) -> exp.Identifier:
    # Not quoted: an expression names it unquoted (``l.id``), and on an engine
    # that folds unquoted names the two must fold alike. An alias is a slug.
    return exp.to_identifier(alias, quoted=False)


def table_as(table: str, alias: str) -> exp.Table:
    return exp.table_(quoted(table), alias=bare_alias(alias))


class ExpressionChecker:
    """Holds a definition's expressions and names to its own tables.

    ``tables`` maps the aliases its expressions name to tables. ``whose`` is
    what it is called in a refusal.
    """

    def __init__(
        self,
        dialect: str,
        tables: Mapping[str, str],
        schema: Mapping[str, TableFacts] | None,
        whose: str = "a profile",
    ) -> None:
        self._whose = whose
        self._dialect = dialect
        self._tables = tables
        self._schema = schema
        self._functions = _ALLOWED_FUNCTIONS.get(dialect, frozenset())
        #: Every column an expression or a join named, by table.
        self.touched: dict[str, set[str]] = {table: set() for table in tables.values()}
        if schema is not None:
            for table in tables.values():
                if table not in schema:
                    raise DatasetSqlError(f"table '{table}' is not in the database")

    def scalar(self, text: str, place: str, own: str | None = None) -> exp.Expr:
        """``text`` parsed, if it is one scalar expression over the definition's tables.

        With ``own``, it is over that one table, whose columns it names with
        no alias; whoever writes it into a statement puts one before each.
        """
        try:
            trees = sqlglot.parse(text, dialect=self._dialect)
        except Exception as e:  # noqa: BLE001 - sqlglot raises several kinds
            raise DatasetSqlError(f"{place}: it does not parse ({e})") from e
        if len(trees) != 1 or trees[0] is None:
            raise DatasetSqlError(f"{place}: one expression, not {len(trees)} statements")
        tree = trees[0]
        for node in tree.walk():
            self._allowed(node, place, own)
        return tree

    def _allowed(self, node: exp.Expr, place: str, own: str | None) -> None:
        if isinstance(node, exp.Anonymous):
            if str(node.this).upper() not in self._functions:
                raise DatasetSqlError(
                    f"{place}: function {node.this}() is not one {self._whose} may call"
                )
            return
        if type(node) not in _ALLOWED:
            what = type(node).__name__
            if isinstance(node, exp.Query | exp.Subquery | exp.Table):
                what = "a subquery or a table"
            elif isinstance(node, exp.AggFunc | exp.Window):
                what = "an aggregate or a window"
            raise DatasetSqlError(
                f"{place}: {what} is not allowed: {self._whose}'s expression is a scalar "
                f"over its own tables ('{node.sql(dialect=self._dialect)[:60]}')"
            )
        if isinstance(node, exp.Column):
            self._column(node, place, own)

    def _column(self, column: exp.Column, place: str, own: str | None) -> None:
        written = column.sql(dialect=self._dialect)
        if own is not None:
            if column.table or column.args.get("db") or column.args.get("catalog"):
                raise DatasetSqlError(
                    f"{place}: '{written}' must be a column of '{own}', with no alias"
                )
            self.known(own, column.name, place)
            return
        if column.args.get("db") or column.args.get("catalog") or not column.table:
            raise DatasetSqlError(
                f"{place}: '{written}' must be alias.column, with one of the profile's "
                f"aliases ({', '.join(self._tables)})"
            )
        table = self._tables.get(column.table)
        if table is None:
            raise DatasetSqlError(f"{place}: '{column.table}' in '{written}' is no alias here")
        self.known(table, column.name, place)

    def known(self, table: str, column: str, place: str) -> None:
        self.touched[table].add(column)
        if self._schema is None:
            return
        names = self._schema[table].columns
        if column not in names and column.casefold() not in {n.casefold() for n in names}:
            raise DatasetSqlError(f"{place}: table '{table}' has no column '{column}'")

    def join_conditions(self, join: Join) -> list[exp.Expr]:
        """``join.match`` as equalities, both sides quoted as the catalog spells them."""
        place = f"joins.{join.alias}.match"
        conditions: list[exp.Expr] = []
        for own, target in join.match.items():
            alias, _, column = target.partition(".")
            self.known(join.table, own, place)
            self.known(self._tables[alias], column, place)
            conditions.append(
                exp.EQ(
                    this=exp.column(quoted(own), bare_alias(join.alias)),
                    expression=exp.column(quoted(column), bare_alias(alias)),
                )
            )
        return conditions

    def reaches_one_row(self, join: Join) -> bool:
        """Whether the catalog shows the join can match one row at most."""
        if self._schema is None:
            return False
        key = self._schema[join.table].primary_key
        return bool(key) and {k.casefold() for k in key} == {c.casefold() for c in join.match}
