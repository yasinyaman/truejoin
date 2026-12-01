"""A Fusion data source backed by the benchmark fixture.

Arm C has to exercise the real pipeline — metric expression, shape derivation,
planner, compiler, DuckDB — so it needs a genuine ``DataSource``. Serving the
fixture rows directly keeps the benchmark independent of a running Warp while
leaving everything above the source untouched.
"""

from __future__ import annotations

from typing import Any

from truejoin.domain.olap.models import (
    ColumnInfo,
    ForeignKey,
    RowSet,
    SourceCapabilities,
    TableSchema,
)
from truejoin.domain.olap.slices import SliceSpec
from truejoin.ports.data_source import fetch_slice_in_memory

# The fixture's column types, as Fusion's catalog would describe them. The
# semantic model is inferred from these, so `tutar` has to read as numeric and
# `islem_tarihi` as a date for a grain to be offered.
SCHEMAS: dict[str, list[tuple[str, str]]] = {
    "subeler": [("sube_kodu", "VARCHAR"), ("sehir", "VARCHAR"), ("bolge", "VARCHAR")],
    "musteriler": [
        ("musteri_id", "INTEGER"),
        ("ad_soyad", "VARCHAR"),
        ("eposta", "VARCHAR"),
        ("sube_kodu", "VARCHAR"),
        ("segment", "VARCHAR"),
        ("acilis_tarihi", "DATE"),
    ],
    "islemler": [
        ("islem_id", "INTEGER"),
        ("musteri_id", "INTEGER"),
        ("tutar", "DOUBLE"),
        ("para_birimi", "VARCHAR"),
        ("islem_turu", "VARCHAR"),
        ("durum", "VARCHAR"),
        ("islem_tarihi", "DATE"),
        ("kanal", "VARCHAR"),
    ],
}


#: The keys the fixture's DDL declares, as a source reports them.
PRIMARY_KEYS = {"subeler": "sube_kodu", "musteriler": "musteri_id", "islemler": "islem_id"}
FOREIGN_KEYS = {
    "musteriler": (ForeignKey("sube_kodu", "subeler", "sube_kodu"),),
    "islemler": (ForeignKey("musteri_id", "musteriler", "musteri_id"),),
}


class FixtureSource:
    """Serves the benchmark tables to Fusion."""

    source_type = "fixture"

    def __init__(
        self, name: str, tables: dict[str, list[dict[str, Any]]], schema: Any = None
    ) -> None:
        self.name = name
        self._tables = tables
        self.connected = False
        # The bank fixture's own types and keys, unless another schema is served.
        self._columns = SCHEMAS
        self._primary = PRIMARY_KEYS
        self._foreign: dict[str, tuple[ForeignKey, ...]] = FOREIGN_KEYS
        if schema is not None:
            self._columns = {n: list(t.columns) for n, t in schema.tables.items()}
            self._primary = {n: t.primary_key for n, t in schema.tables.items()}
            self._foreign = {n: t.foreign_keys for n, t in schema.tables.items()}

    def connect(self) -> None:
        self.connected = True

    def close(self) -> None:
        self.connected = False

    def discover_schema(self) -> dict[str, TableSchema]:
        return {
            table: TableSchema(
                columns=[ColumnInfo(name=n, type=t) for n, t in self._columns[table]],
                row_count=len(rows),
                row_estimate=len(rows),
                primary_key=(self._primary[table],),
                foreign_keys=tuple(
                    key
                    for key in self._foreign.get(table, ())
                    if key.references_table in self._tables
                ),
            )
            for table, rows in self._tables.items()
        }

    def fetch_table(self, table: str, max_rows: int | None = None) -> RowSet:
        rows = self._tables[table]
        if max_rows is not None:
            rows = rows[:max_rows]
        # Column order comes from the records, which the fixture builds in
        # schema order, so the RowSet lines up with discover_schema.
        return RowSet.from_records(rows)

    def fetch_slice(self, table: str, spec: SliceSpec, max_rows: int | None = None):
        # The fixture is tiny, so the generic in-memory helper is exactly right:
        # it applies the slice's own predicates and projection.
        return fetch_slice_in_memory(self, table, spec, max_rows)

    def estimate_slice(self, table: str, spec: SliceSpec) -> int | None:
        return sum(1 for row in self._tables[table] if spec.matches(row))

    @property
    def capabilities(self) -> SourceCapabilities:
        return SourceCapabilities(pushdown=False, slices=True, arrow=False, row_estimates=True)

    @property
    def supports_pushdown(self) -> bool:
        return False


def fixture_factory(tables: dict[str, list[dict[str, Any]]], schema: Any = None):
    """A ``SourceFactory`` serving ``tables`` (of ``schema``, a ``BenchSchema``, when given)."""

    def create(name: str, config: Any) -> FixtureSource:
        return FixtureSource(name, tables, schema)

    return create
