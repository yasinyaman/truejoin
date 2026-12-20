"""Port: the SELECT a profile stands for, in its source database's own SQL.

A profile's expressions were written outside this process (by discovery, a
model, a person, or a file from elsewhere) and will run on the source
database, through an account that is not this server's. The compiler is
where they are held to what a profile may say.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from truejoin.domain.dashboards.profile import Profile


class DatasetSqlError(ValueError):
    """A profile whose SQL cannot be written: a refused expression or an unknown name."""


@dataclass(frozen=True, slots=True)
class TableFacts:
    """What the database's catalog says of one table."""

    columns: frozenset[str]
    primary_key: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CompiledDataset:
    """A profile as one SELECT, one output column per bound role."""

    sql: str
    columns: tuple[str, ...]
    #: Aliases of joins not shown to reach a single row: the joined column is
    #: not the table's whole primary key, or no schema was given. Each can
    #: multiply rows until the data says otherwise.
    unproven_joins: tuple[str, ...]
    #: Every column the profile reads, by table: what it needs a database to have.
    touched: dict[str, frozenset[str]] = field(default_factory=dict)


class DatasetSqlCompiler(Protocol):
    def compile(
        self,
        profile: Profile,
        schema: Mapping[str, TableFacts] | None = None,
        *,
        extra: Mapping[str, str] | None = None,
        filtered: bool = True,
    ) -> CompiledDataset:
        """Write ``profile`` as a SELECT in its own dialect.

        With ``schema`` (table name to facts), every table and column the
        profile names must be in it. ``extra`` adds output columns (name to
        expression, held to the same rule as a role's) for a check that needs
        to see more than the roles; ``filtered=False`` leaves the profile's
        conditions out, for a check that counts what they exclude.

        Raises:
            DatasetSqlError: For an expression that is more than a scalar
                over the profile's own tables, or a name the schema lacks.
        """
        ...
