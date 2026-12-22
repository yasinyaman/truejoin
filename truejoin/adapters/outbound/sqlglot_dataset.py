"""A profile written as one SELECT of its source database's dialect.

Every expression of a profile is parsed and held to an **allow list**: the
node types a scalar over the profile's own tables is made of. A deny list was
tried first and is not enough: `pg_read_file('/etc/passwd')`,
`query_to_xml('select * from users', ...)`, `LOAD_FILE(...)`,
`UTL_HTTP.REQUEST(...)` all parse as an ordinary function call, with no
subquery or table in sight. What is not on the list is refused by name.

What is judged is what is written. The parser keeps some operands (a unit, a
type, a character set) as one node whatever was inside their quotes, and the
writer puts them out bare, so a tree of allowed nodes can be written as SQL
that is none of them. An accepted expression is therefore written, read again
and judged again, and an operand that is not a column is a bare word, a number
or a string. A new kind of operand on the list needs an attack input in
``tests/dashboards/adapters/test_allow_list.py``.

Identifiers inside an expression keep the quoting their author gave them
(Oracle folds an unquoted name, so quoting one would change which column it
is). Table names and the join columns come from the profile as the catalog
spells them and are always quoted, as are the output columns.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping

import sqlglot
from sqlglot import exp
from sqlglot.tokens import TokenType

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

#: What is written without quotes is one word to the database as well. The parser takes any
#: character it does not know into a name, and an engine may read a control character as a space.
_BARE_NAME = re.compile(r"[\w$#]+")
#: A unit, a character set, what a size is counted in.
_BARE_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
#: The types SQL Server has with no limit, written with the word MAX for a size.
_MAX_TYPES = frozenset(
    {exp.DataType.Type.VARCHAR, exp.DataType.Type.NVARCHAR, exp.DataType.Type.VARBINARY}
)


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

        sql = query.sql(dialect=profile.dialect, pretty=True, comments=False)
        reads_only(sql, profile.dialect, profile.tables)
        return CompiledDataset(
            sql=sql,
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


def reads_only(
    sql: str, dialect: str, tables: Collection[str], steps: Collection[str] = ()
) -> None:
    """Hold a finished statement to the tables it was written over.

    The second net under :class:`ExpressionChecker`: whatever an expression got past
    it, a statement that reads another table is not handed out. ``steps`` are the
    names of the statement's own common table expressions.

    Raises:
        DatasetSqlError: It is not one query over those. The statement is not in the message.
    """
    try:
        trees = sqlglot.parse(sql, dialect=dialect)
    except Exception:  # noqa: BLE001 - sqlglot raises several kinds, and quotes the statement
        trees = []
    if len(trees) != 1 or not isinstance(trees[0], exp.Query):
        raise DatasetSqlError("the statement written does not read back as one query")
    tree = trees[0]
    made = [step.alias for step in tree.find_all(exp.CTE)]
    if sorted(made) != sorted(steps):
        raise DatasetSqlError("the statement written has a step the definition did not make")
    for source in tree.find_all(exp.From, exp.Join, exp.Table, exp.Lateral, exp.Unnest):
        if isinstance(source, exp.From | exp.Join):
            ours = isinstance(source.this, exp.Table | exp.Subquery)
        else:
            ours = (
                isinstance(source, exp.Table)
                and isinstance(source.this, exp.Identifier)
                and not source.args.get("db")
                and not source.args.get("catalog")
                and (source.name in tables or source.name in steps)
            )
        if not ours:
            raise DatasetSqlError(
                "the statement written reads something other than the definition's own tables"
            )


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

        What is returned is what the accepted expression reads back as once written.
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
        self._max_is_bare(text, tree, place)
        return self._read_back(tree, place, own)

    def _read_back(self, tree: exp.Expr, place: str, own: str | None) -> exp.Expr:
        """``tree`` as the database will read it: written, read again and judged again."""
        written = tree.sql(dialect=self._dialect, comments=False)
        try:
            trees = sqlglot.parse(written, dialect=self._dialect)
        except Exception as e:  # noqa: BLE001 - sqlglot raises several kinds
            raise DatasetSqlError(f"{place}: as SQL it does not read back") from e
        if len(trees) != 1 or trees[0] is None:
            raise DatasetSqlError(f"{place}: as SQL it does not read back as one expression")
        again = trees[0]
        for node in again.walk():
            self._allowed(node, f"{place}: read back from its SQL", own)
        if again.sql(dialect=self._dialect, comments=False) != written:
            raise DatasetSqlError(f"{place}: as SQL it reads back as something else")
        return again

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
        elif isinstance(node, exp.Identifier):
            self._name(node, place)
        elif isinstance(node, exp.DataType | exp.DataTypeParam):
            self._type(node, place)
        elif isinstance(node, exp.Var | exp.Extract):
            self._word(node, place)

    def _name(self, name: exp.Identifier, place: str) -> None:
        """A quoted name only names a column, and one with no quotes is one word."""
        if name.quoted and not isinstance(name.parent, exp.Column):
            raise DatasetSqlError(
                f"{place}: {self._shown(name)} is a quoted name, which only a column may have"
            )
        if not name.quoted and not _BARE_NAME.fullmatch(name.name):
            raise DatasetSqlError(f"{place}: {self._shown(name)} is a name only in quotes")

    def _type(self, node: exp.DataType | exp.DataTypeParam, place: str) -> None:
        """A type is one the engine has built in, and its size is a number."""
        if isinstance(node, exp.DataTypeParam):
            number = isinstance(node.this, exp.Literal) and node.this.is_number
            if not number and not self._is_max(node):
                raise DatasetSqlError(
                    f"{place}: a type's size is a number, not {self._shown(node)}"
                )
            return
        kind = node.args.get("kind")
        built_in = isinstance(node.this, exp.DataType.Type) and (
            node.this != exp.DataType.Type.USERDEFINED
        )
        if node.this == exp.DataType.Type.CHARACTER_SET:
            built_in = isinstance(kind, exp.Var)  # which is held to a bare word
        elif kind is not None:
            built_in = False
        if not built_in or any(
            not isinstance(part, exp.DataType | exp.DataTypeParam) for part in node.expressions
        ):
            raise DatasetSqlError(f"{place}: {self._shown(node)} is not a built-in type")

    def _is_max(self, size: exp.DataTypeParam) -> bool:
        """Whether a size is SQL Server's MAX: alone, of a type that has one."""
        kind = size.parent
        return (
            self._dialect == "tsql"
            and isinstance(size.this, exp.Var)
            and size.this.name == "MAX"
            and size.args.get("expression") is None
            and isinstance(kind, exp.DataType)
            and kind.this in _MAX_TYPES
            and len(kind.expressions) == 1
        )

    def _max_is_bare(self, text: str, tree: exp.Expr, place: str) -> None:
        """Every MAX of ``tree`` was written with no quotes, which the parser does not say.

        ``[MAX]`` and ``MAX`` are one node, so each has to be found in the text as it stands.
        """
        sizes = sum(self._is_max(size) for size in tree.find_all(exp.DataTypeParam))
        if not sizes:
            return
        tokens = sqlglot.tokenize(text, read=self._dialect)
        names = {kind.value for kind in _MAX_TYPES}
        bare = sum(
            kind.text.upper() in names
            and opened.token_type == TokenType.L_PAREN
            and word.text.upper() == "MAX"
            and word.token_type not in (TokenType.IDENTIFIER, TokenType.STRING)
            for kind, opened, word in zip(tokens, tokens[1:], tokens[2:], strict=False)
        )
        if bare != sizes:
            raise DatasetSqlError(f"{place}: a type's size is a number or MAX, with no quotes")

    def _word(self, node: exp.Var | exp.Extract, place: str) -> None:
        """A unit is a bare word, as is any other operand that is written as it stands."""
        word = node.this if isinstance(node, exp.Extract) else node
        if not (isinstance(word, exp.Var) and _BARE_WORD.fullmatch(word.name)):
            raise DatasetSqlError(
                f"{place}: {self._shown(word)} must be a bare word, "
                "as a unit or a character set is, with no quotes"
            )

    def _shown(self, node: exp.Expr) -> str:
        return f"'{node.sql(dialect=self._dialect)[:60]}'"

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
