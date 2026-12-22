"""Writes the dashboard demo's approved catalog of `satis` into scripts/dashboard-demo/catalogs/.

What a reviewer leaves behind on the Catalog screen: a name and a description
for each table in Turkish and English, the relationships between them checked
against the data, everything approved. Made from the product's own models,
because making it through the product needs a model to analyse the tables
first. It is what discovery reads beside the database: `siparis.personel_id`
is declared nowhere in satis.sql, and this catalog says it is the sales rep.
Run again after changing either:

    uv run python scripts/dashboard-demo/make_catalog.py
"""

from pathlib import Path

from truejoin.adapters.outbound.catalog_store.file_store import CatalogFileStore
from truejoin.domain.catalog import catalog_review
from truejoin.domain.catalog.catalog import (
    ColumnCatalogEntry,
    DatabaseCatalog,
    LocalizedText,
    RelationshipInfo,
    TableCatalogEntry,
)

HERE = Path(__file__).parent


def said(tr: str, en: str) -> LocalizedText:
    return LocalizedText(texts={"tr": tr, "en": en})


def column(name: str, kind: str, tr: str, en: str, **flags) -> ColumnCatalogEntry:
    return ColumnCatalogEntry(name=name, data_type=kind, description=said(tr, en), **flags)


def key(name: str = "id") -> ColumnCatalogEntry:
    return column(name, "integer", "Kayıt numarası", "Record id", is_primary_key=True)


def points(column_name: str, table: str, tr: str, en: str) -> RelationshipInfo:
    """Many rows here to one there, borne out by the data when it was analysed."""
    return RelationshipInfo(
        source_column=column_name,
        target_table=table,
        target_column="id",
        relationship_type="many-to-one",
        description=said(tr, en),
        verified=True,
    )


def table(
    name: str,
    human: tuple[str, str],
    about: tuple[str, str],
    columns: list[ColumnCatalogEntry],
    relationships: list[RelationshipInfo] | None = None,
) -> TableCatalogEntry:
    return TableCatalogEntry(
        table_name=name,
        human_name=said(*human),
        description=said(*about),
        columns=columns,
        primary_key="id",
        relationships=relationships or [],
    )


def build() -> DatabaseCatalog:
    tables = [
        table(
            "bolge", ("Bölge", "Region"), ("Satış bölgeleri", "The sales regions"),
            [key(), column("ad", "varchar", "Bölgenin adı", "Region name")],
        ),
        table(
            "il", ("İl", "City"), ("Müşterilerin bulunduğu iller", "The cities customers are in"),
            [
                key(),
                column("ad", "varchar", "İlin adı", "City name"),
                column("bolge_id", "integer", "Bağlı olduğu bölge", "Its region", is_foreign_key=True),
            ],
            [points("bolge_id", "bolge", "Her il bir bölgededir", "Each city is in one region")],
        ),
        table(
            "personel", ("Satış temsilcisi", "Sales rep"),
            ("Siparişleri alan satış temsilcileri", "The sales reps who take the orders"),
            [
                key(),
                column("ad_soyad", "varchar", "Adı ve soyadı", "Full name"),
                column("bolge_id", "integer", "Çalıştığı bölge", "The region they work in", is_foreign_key=True),
            ],
            [points("bolge_id", "bolge", "Her temsilci bir bölgede çalışır", "Each rep works in one region")],
        ),
        table(
            "musteri", ("Müşteri", "Customer"),
            ("Toptancının müşterileri: marketler, oteller, lokantalar", "The wholesaler's customers: shops, hotels, restaurants"),
            [
                key(),
                column("kod", "varchar", "Müşteri kodu", "Customer code"),
                column("unvan", "varchar", "Ticari unvanı", "Trading name"),
                column("segment", "varchar", "Müşteri segmenti", "Customer segment"),
                column("il_id", "integer", "Bulunduğu il", "Its city", is_foreign_key=True),
                column("kayit_tarihi", "date", "Müşteri olduğu tarih", "When it became a customer"),
            ],
            [points("il_id", "il", "Her müşteri bir ildedir", "Each customer is in one city")],
        ),
        table(
            "urun_grubu", ("Ürün grubu", "Product group"), ("Ürünlerin grupları", "The groups products fall in"),
            [key(), column("ad", "varchar", "Grubun adı", "Group name")],
        ),
        table(
            "urun", ("Ürün", "Product"), ("Satılan ürünler", "The products sold"),
            [
                key(),
                column("kod", "varchar", "Ürün kodu", "Product code"),
                column("ad", "varchar", "Ürünün adı", "Product name"),
                column("grup_id", "integer", "Ürün grubu", "Product group", is_foreign_key=True),
                column("birim", "varchar", "Satış birimi", "Unit sold in"),
                column("liste_fiyati", "numeric", "Liste fiyatı", "List price"),
            ],
            [points("grup_id", "urun_grubu", "Her ürün bir gruptadır", "Each product is in one group")],
        ),
        table(
            "siparis", ("Sipariş", "Order"), ("Müşterilerin siparişleri", "The customers' orders"),
            [
                key(),
                column("siparis_no", "varchar", "Sipariş numarası", "Order number"),
                column("siparis_tarihi", "date", "Siparişin tarihi", "Order date"),
                column("musteri_id", "integer", "Siparişi veren müşteri", "The customer who ordered", is_foreign_key=True),
                column("personel_id", "integer", "Siparişi alan satış temsilcisi", "The sales rep who took it"),
                column("durum", "varchar", "Durumu: onaylandı, taslak, iptal", "Status: confirmed, draft, cancelled"),
                column("toplam_tutar", "numeric", "Siparişin toplam tutarı", "The order's total"),
                column("olusturma_zamani", "timestamp", "Kaydın oluşturulduğu an", "When the record was made"),
            ],
            [
                points("musteri_id", "musteri", "Her siparişin bir müşterisi vardır", "Each order has one customer"),
                # Declared nowhere in the database: the catalog is what says it.
                points("personel_id", "personel", "Her siparişi bir satış temsilcisi alır", "Each order is taken by one sales rep"),
            ],
        ),
        table(
            "siparis_kalemi", ("Sipariş kalemi", "Order line"), ("Siparişlerin satırları", "The lines of the orders"),
            [
                key(),
                column("siparis_id", "integer", "Ait olduğu sipariş", "Its order", is_foreign_key=True),
                column("sira", "integer", "Siparişteki sırası", "Its place in the order"),
                column("urun_id", "integer", "Satılan ürün", "The product sold", is_foreign_key=True),
                column("miktar", "numeric", "Miktar", "Quantity"),
                column("birim_fiyat", "numeric", "Birim fiyat", "Unit price"),
                column("iskonto_orani", "numeric", "İskonto oranı", "Discount rate"),
                column("tutar", "numeric", "Satırın tutarı", "The line's amount"),
            ],
            [
                points("siparis_id", "siparis", "Her kalem bir siparişin satırıdır", "Each line belongs to one order"),
                points("urun_id", "urun", "Her kalem bir ürünü satar", "Each line sells one product"),
            ],
        ),
    ]  # fmt: skip
    catalog = DatabaseCatalog(
        database_name="satis",
        database_type="postgresql",
        description=said(
            "Uydurma bir toptancının iki yıllık satışları",
            "A made-up wholesaler's sales over two years",
        ),
        tables={t.table_name: t for t in tables},
        languages=["tr", "en"],
    )
    catalog_review.approve_catalog(catalog)
    return catalog


if __name__ == "__main__":
    print(CatalogFileStore(HERE / "catalogs").save(build()))
