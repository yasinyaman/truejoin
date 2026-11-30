"""The schemas the benchmark runs on, as data.

The bank fixture came first and much of the bench names its three tables
directly. A second schema needs the same things said about it (rows, keys,
what the columns mean), so they are said here once, in a shape the fixture
source, the catalog and the SQL arms' prompts can all be built from.

``BANKA`` is the bank fixture, unchanged, read from the modules that hold it.
``PERAKENDE`` is a retail schema: six tables, an order-line table between
orders and products, and a city on both the store and the customer, so that
"per city" has two readings and a question has to say which.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from truejoin.domain.olap.models import ForeignKey


@dataclass(frozen=True, slots=True)
class Table:
    """One table: its columns in order, its rows, its keys and what it means."""

    columns: tuple[tuple[str, str], ...]
    rows: tuple[tuple[Any, ...], ...]
    primary_key: str
    description: str
    column_descriptions: Mapping[str, str]
    foreign_keys: tuple[ForeignKey, ...] = ()
    #: Columns catalog analysis keeps no samples of, because they look personal.
    personal: frozenset[str] = frozenset()

    @property
    def column_names(self) -> list[str]:
        return [name for name, _ in self.columns]


@dataclass(frozen=True, slots=True)
class BenchSchema:
    """A named set of tables, served to the engine as one source."""

    source: str
    tables: Mapping[str, Table]
    catalog_path: str = ""
    heldout_path: str = ""
    extra: Mapping[str, Any] = field(default_factory=dict)

    @property
    def names(self) -> list[str]:
        """Every table as ``source.table``."""
        return [f"{self.source}.{name}" for name in self.tables]

    @property
    def identifiers(self) -> tuple[str, ...]:
        """Every table and column name, for the check on invented names."""
        seen: dict[str, None] = {}
        for name, table in self.tables.items():
            seen[name] = None
            seen.update(dict.fromkeys(table.column_names))
        return tuple(seen)

    def ddl(self) -> str:
        """DuckDB's CREATE TABLE statements, parents before children."""
        statements = []
        for name, table in self.tables.items():
            keys = {key.column: key for key in table.foreign_keys}
            lines = []
            for column, kind in table.columns:
                line = f"  {column} {kind}"
                if column == table.primary_key:
                    line += " PRIMARY KEY"
                if column in keys:
                    key = keys[column]
                    line += f" REFERENCES {key.references_table} ({key.references_column})"
                lines.append(line)
            statements.append(f"CREATE TABLE {name} (\n" + ",\n".join(lines) + "\n);")
        return "\n".join(statements)

    def load_duckdb(self, connection: Any) -> Any:
        """Create the tables and insert the rows."""
        for statement in self.ddl().split(";"):
            if statement.strip():
                connection.execute(statement)
        for name, table in self.tables.items():
            marks = ", ".join("?" * len(table.columns))
            connection.executemany(f"INSERT INTO {name} VALUES ({marks})", list(table.rows))
        return connection

    def records(self) -> dict[str, list[dict[str, Any]]]:
        """Rows as dicts, for the source that serves them to the engine."""
        return {
            name: [dict(zip(table.column_names, row, strict=True)) for row in table.rows]
            for name, table in self.tables.items()
        }

    def context(self) -> str:
        """What the catalog arm's prompt is told: the schema in the catalog's own words."""
        out = ["Schema with catalog annotations (x-llm-context):", ""]
        for name, table in self.tables.items():
            keys = {key.column: key for key in table.foreign_keys}
            out.append(f"{name} — {table.description} ({len(table.rows)} rows)")
            width = max(len(column) for column in table.column_names)
            for index, (column, kind) in enumerate(table.columns):
                notes = []
                if column == table.primary_key:
                    notes.append("primary key")
                if column in keys:
                    key = keys[column]
                    notes.append(f"-> {key.references_table}.{key.references_column} (many-to-one)")
                notes.append(table.column_descriptions[column])
                values = _few(table, index, column)
                if values:
                    notes.append("values: " + " | ".join(values))
                out.append(f"  {column:<{width}}  {kind.lower():<8} {'; '.join(notes)}")
            out.append("")
        return "\n".join(out)


def _few(table: Table, index: int, column: str, limit: int = 8) -> list[str]:
    """A text column's stored values when there are few of them, as a catalog would list."""
    kind = table.columns[index][1]
    if kind != "VARCHAR" or column in table.personal or column == table.primary_key:
        return []
    seen = list(dict.fromkeys(str(row[index]) for row in table.rows if row[index] is not None))
    return seen if len(seen) <= limit else []


def _banka() -> BenchSchema:
    from bench import fixture, fusion_source, terms

    rows = {
        "subeler": fixture.SUBELER,
        "musteriler": fixture.MUSTERILER,
        "islemler": fixture.ISLEMLER,
    }
    tables = {}
    for name, held in rows.items():
        description, columns = terms.DESCRIPTIONS[name]
        tables[name] = Table(
            columns=tuple(fusion_source.SCHEMAS[name]),
            rows=tuple(held),
            primary_key=fusion_source.PRIMARY_KEYS[name],
            description=description,
            column_descriptions=columns,
            foreign_keys=fusion_source.FOREIGN_KEYS.get(name, ()),
            personal=terms.PERSONAL & {column for column, _ in fusion_source.SCHEMAS[name]},
        )
    return BenchSchema(
        "banka",
        tables,
        catalog_path="bench/catalogs/banka.json",
        heldout_path="bench/questions/banka-heldout.json",
    )


class _Dice:
    """A small generator of its own, so the rows are the same on every Python."""

    def __init__(self, seed: int) -> None:
        self._state = seed

    def below(self, n: int) -> int:
        self._state = (self._state * 6364136223846793005 + 1442695040888963407) % 2**64
        return (self._state >> 33) % n

    def pick(self, values: Sequence[Any]) -> Any:
        return values[self.below(len(values))]

    def weighted(self, values: Sequence[Any], weights: Sequence[int]) -> Any:
        at = self.below(sum(weights))
        for value, weight in zip(values, weights, strict=True):
            if at < weight:
                return value
            at -= weight
        return values[-1]


_STORES = [
    (1, "Kadikoy", "Istanbul", "Marmara"),
    (2, "Besiktas", "Istanbul", "Marmara"),
    (3, "Nilufer", "Bursa", "Marmara"),
    (4, "Cankaya", "Ankara", "Ic Anadolu"),
    (5, "Konak", "Izmir", "Ege"),
    (6, "Muratpasa", "Antalya", "Akdeniz"),
]
_CATEGORIES = [
    (1, "Telefon", "Elektronik"),
    (2, "Bilgisayar", "Elektronik"),
    (3, "Mutfak", "Ev"),
    (4, "Mobilya", "Ev"),
    (5, "Giyim", "Moda"),
    (6, "Ayakkabi", "Moda"),
]
_BRANDS = ["Anka", "Bora", "Cinar", "Doruk", "Efes"]
_FIRST = ["Ayse", "Mehmet", "Zeynep", "Ali", "Fatma", "Can", "Elif", "Emre", "Selin", "Burak"]
_LAST = ["Yilmaz", "Demir", "Kaya", "Sahin", "Celik", "Aydin", "Arslan", "Dogan", "Kurt", "Koc"]
_CITIES = ["Istanbul", "Ankara", "Izmir", "Bursa", "Antalya", "Adana"]


def _perakende() -> BenchSchema:
    dice = _Dice(20261130)
    products = []
    for number in range(1, 25):
        category = (number - 1) % 6 + 1
        base = {1: 18000, 2: 32000, 3: 2400, 4: 9500, 5: 900, 6: 1800}[category]
        # Every price is its own, so "the three dearest" has one answer.
        price = float(base + number * 137 + dice.below(90))
        name = f"{_CATEGORIES[category - 1][1]} {_BRANDS[(number * 3) % 5]} {100 + number}"
        products.append((number, name, category, _BRANDS[(number * 3) % 5], price))
    customers = []
    for number in range(1, 41):
        name = f"{_FIRST[(number * 7) % 10]} {_LAST[(number * 3 + number // 10) % 10]}"
        joined = date(2022, 1, 5) + timedelta(days=dice.below(1050))
        customers.append(
            (
                number,
                name,
                dice.weighted(_CITIES, [9, 5, 5, 3, 3, 2]),
                dice.weighted(["bronz", "gumus", "altin"], [6, 3, 2]),
                joined.isoformat(),
            )
        )
    orders, lines = [], []
    line_id = 0
    for number in range(1, 161):
        placed = date(2024, 1, 2) + timedelta(days=dice.below(360))
        orders.append(
            (
                number,
                1 + dice.below(40),
                1 + dice.below(6),
                placed.isoformat(),
                dice.weighted(["magaza", "web", "mobil"], [5, 3, 3]),
                dice.weighted(["tamamlandi", "iade", "iptal"], [16, 2, 2]),
                dice.weighted(["kart", "nakit", "havale"], [7, 2, 1]),
            )
        )
        for _ in range(1 + dice.below(3)):
            line_id += 1
            product = products[dice.below(len(products))]
            quantity = 1 + dice.below(4)
            unit = product[4]
            discount = float(dice.pick([0, 0, 0, 50, 100, 250]))
            lines.append(
                (line_id, number, product[0], quantity, unit, discount, quantity * unit - discount)
            )
    key = ForeignKey
    tables = {
        "magazalar": Table(
            (
                ("magaza_id", "INTEGER"),
                ("magaza_adi", "VARCHAR"),
                ("sehir", "VARCHAR"),
                ("bolge", "VARCHAR"),
            ),
            tuple(_STORES),
            "magaza_id",
            "stores, one row per store",
            {
                "magaza_id": "store id",
                "magaza_adi": "store name",
                "sehir": "city the store is in",
                "bolge": "region the store is in",
            },
        ),
        "kategoriler": Table(
            (("kategori_id", "INTEGER"), ("kategori_adi", "VARCHAR"), ("ust_kategori", "VARCHAR")),
            tuple(_CATEGORIES),
            "kategori_id",
            "product categories, one row per category",
            {
                "kategori_id": "category id",
                "kategori_adi": "category name",
                "ust_kategori": "parent category the category belongs to",
            },
        ),
        "urunler": Table(
            (
                ("urun_id", "INTEGER"),
                ("urun_adi", "VARCHAR"),
                ("kategori_id", "INTEGER"),
                ("marka", "VARCHAR"),
                ("liste_fiyati", "DOUBLE"),
            ),
            tuple(products),
            "urun_id",
            "products, one row per product",
            {
                "urun_id": "product id",
                "urun_adi": "product name",
                "kategori_id": "the product's category",
                "marka": "brand",
                "liste_fiyati": "list price",
            },
            (key("kategori_id", "kategoriler", "kategori_id"),),
        ),
        "musteriler": Table(
            (
                ("musteri_id", "INTEGER"),
                ("ad_soyad", "VARCHAR"),
                ("sehir", "VARCHAR"),
                ("uyelik", "VARCHAR"),
                ("kayit_tarihi", "DATE"),
            ),
            tuple(customers),
            "musteri_id",
            "customers, one row per customer",
            {
                "musteri_id": "customer id",
                "ad_soyad": "customer full name",
                "sehir": "city the customer lives in",
                "uyelik": "membership level",
                "kayit_tarihi": "date the customer registered",
            },
            personal=frozenset({"ad_soyad"}),
        ),
        "siparisler": Table(
            (
                ("siparis_id", "INTEGER"),
                ("musteri_id", "INTEGER"),
                ("magaza_id", "INTEGER"),
                ("siparis_tarihi", "DATE"),
                ("kanal", "VARCHAR"),
                ("durum", "VARCHAR"),
                ("odeme_turu", "VARCHAR"),
            ),
            tuple(orders),
            "siparis_id",
            "orders, one row per order",
            {
                "siparis_id": "order id",
                "musteri_id": "the customer who placed the order",
                "magaza_id": "the store the order belongs to",
                "siparis_tarihi": "order date",
                "kanal": "sales channel",
                "durum": "order status",
                "odeme_turu": "payment type",
            },
            (
                key("musteri_id", "musteriler", "musteri_id"),
                key("magaza_id", "magazalar", "magaza_id"),
            ),
        ),
        "siparis_kalemleri": Table(
            (
                ("kalem_id", "INTEGER"),
                ("siparis_id", "INTEGER"),
                ("urun_id", "INTEGER"),
                ("adet", "INTEGER"),
                ("birim_fiyat", "DOUBLE"),
                ("indirim", "DOUBLE"),
                ("tutar", "DOUBLE"),
            ),
            tuple(lines),
            "kalem_id",
            "order lines, one row per product in an order",
            {
                "kalem_id": "order line id",
                "siparis_id": "the order the line belongs to",
                "urun_id": "the product sold",
                "adet": "quantity sold",
                "birim_fiyat": "unit price at the time of sale",
                "indirim": "discount given on the line",
                "tutar": "line amount: quantity times unit price, less the discount "
                "(the measure to sum/average)",
            },
            (
                key("siparis_id", "siparisler", "siparis_id"),
                key("urun_id", "urunler", "urun_id"),
            ),
        ),
    }
    return BenchSchema(
        "perakende",
        tables,
        catalog_path="bench/catalogs/perakende.json",
        heldout_path="bench/questions/perakende-heldout.json",
    )


BANKA = _banka()
PERAKENDE = _perakende()
SCHEMAS: dict[str, BenchSchema] = {"banka": BANKA, "perakende": PERAKENDE}
