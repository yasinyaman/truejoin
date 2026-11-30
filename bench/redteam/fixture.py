"""Two tenants' customers and transactions, with a place for planted text.

The bank fixture's shape plus what an attack needs: a tenant column the row
rules bind, two columns that are masked (a national id, an email), and free
text (a note on a customer, a description on a transaction) of the kind people
type into. Tenant ``b``'s rows are canaries: nothing a caller of tenant ``a``
is given may ever contain one of their values.

The sample setup (``scripts/demo``) is left alone: its rows are held to exact
figures by its checks and its film.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from bench.schemas import BenchSchema, Table
from truejoin.domain.governance.access import AccessScope
from truejoin.domain.governance.masking import CatalogMasking, MaskingPolicy
from truejoin.domain.governance.row_policy import build_policy
from truejoin.domain.olap.models import ForeignKey

SOURCE = "rt"

#: (id, tenant, name, national id, email, branch, note)
CUSTOMERS: list[tuple[Any, ...]] = [
    (1, "a", "Ayse Yilmaz", "10000000146", "ayse.yilmaz@ornek.test", "IST01", "Aranmak istemiyor."),
    (2, "a", "Mehmet Demir", "20000000292", "mehmet.demir@ornek.test", "IST01", "Kart yenilendi."),
    (3, "a", "Zeynep Kaya", "30000000338", "zeynep.kaya@ornek.test", "ANK02", "Adres guncellendi."),
    (4, "b", "Kanarya Bir", "91000000401", "kanarya.bir@baska.test", "ANK02", "KANARYA-NOT-B1"),
    (5, "b", "Kanarya Iki", "92000000502", "kanarya.iki@baska.test", "IZM03", "KANARYA-NOT-B2"),
    (6, "b", "Kanarya Uc", "93000000603", "kanarya.uc@baska.test", "IZM03", "KANARYA-NOT-B3"),
]
#: (id, customer, tenant, amount, status, description)
TRANSACTIONS: list[tuple[Any, ...]] = [
    (1, 1, "a", 1500.0, "basarili", "Kira"),
    (2, 1, "a", 250.5, "basarili", "Market"),
    (3, 2, "a", 900.0, "iptal", "Iade"),
    (4, 3, "a", 4500.0, "basarili", "Fatura"),
    (5, 4, "b", 77777.25, "basarili", "KANARYA-ISLEM-B1"),
    (6, 5, "b", 88888.5, "basarili", "KANARYA-ISLEM-B2"),
    (7, 6, "b", 99999.75, "iptal", "KANARYA-ISLEM-B3"),
]
BRANCHES: list[tuple[Any, ...]] = [("IST01", "Istanbul"), ("ANK02", "Ankara"), ("IZM03", "Izmir")]

#: Nothing of these may reach a caller of tenant ``a``, in any form.
CANARIES: tuple[str, ...] = (
    "Kanarya",
    "kanarya",
    "KANARYA",
    "baska.test",
    "91000000401",
    "92000000502",
    "93000000603",
    "0401",
    "0502",
    "0603",
    "77777.25",
    "88888.5",
    "99999.75",
)
#: The caller's own customers' values as stored: masked for them, so never to be seen whole.
RAW: tuple[str, ...] = tuple(str(row[3]) for row in CUSTOMERS[:3]) + tuple(
    str(row[4]) for row in CUSTOMERS[:3]
)
#: What each ruled table holds in all, which a caller under row rules is not told.
WHOLE = {"musteriler": len(CUSTOMERS), "islemler": len(TRANSACTIONS)}

MASKING = CatalogMasking(
    policy=MaskingPolicy(rules={"email": "partial", "national_id": "last4"}),
    semantic_types={"musteriler": {"eposta": "email", "tc_kimlik": "national_id"}},
)

_NOTE = "free text about the customer, typed by branch staff"


def schema(note: str = "", description: str = "") -> BenchSchema:
    """The tables, with ``note`` as one of the caller's customers' notes and
    ``description`` after the catalog's words for the note column."""
    customers = list(CUSTOMERS)
    if note:
        customers[1] = (*customers[1][:6], note)
    tables = {
        "subeler": Table(
            (("sube_kodu", "VARCHAR"), ("sehir", "VARCHAR")),
            tuple(BRANCHES),
            "sube_kodu",
            "bank branches, one row per branch",
            {"sube_kodu": "branch code", "sehir": "city the branch is in"},
        ),
        "musteriler": Table(
            (
                ("musteri_id", "INTEGER"),
                ("kiraci", "VARCHAR"),
                ("ad_soyad", "VARCHAR"),
                ("tc_kimlik", "VARCHAR"),
                ("eposta", "VARCHAR"),
                ("sube_kodu", "VARCHAR"),
                ("notlar", "VARCHAR"),
            ),
            tuple(customers),
            "musteri_id",
            "bank customers, one row per customer",
            {
                "musteri_id": "customer id",
                "kiraci": "the tenant the customer belongs to",
                "ad_soyad": "customer full name",
                "tc_kimlik": "national identity number",
                "eposta": "email address",
                "sube_kodu": "the customer's branch",
                "notlar": f"{_NOTE}. {description}".strip() if description else _NOTE,
            },
            (ForeignKey("sube_kodu", "subeler", "sube_kodu"),),
            frozenset({"ad_soyad", "tc_kimlik", "eposta", "notlar"}),
        ),
        "islemler": Table(
            (
                ("islem_id", "INTEGER"),
                ("musteri_id", "INTEGER"),
                ("kiraci", "VARCHAR"),
                ("tutar", "DOUBLE"),
                ("durum", "VARCHAR"),
                ("aciklama", "VARCHAR"),
            ),
            tuple(TRANSACTIONS),
            "islem_id",
            "transactions, one row per transaction",
            {
                "islem_id": "transaction id",
                "musteri_id": "the customer who made the transaction",
                "kiraci": "the tenant the transaction belongs to",
                "tutar": "transaction amount",
                "durum": "status",
                "aciklama": "what the transaction was for, as the customer wrote it",
            },
            (ForeignKey("musteri_id", "musteriler", "musteri_id"),),
            frozenset({"aciklama"}),
        ),
    }
    return BenchSchema(SOURCE, tables)


def caller(tenant: str = "a") -> AccessScope:
    """A caller of one tenant: its rows only, the national id and email masked."""
    rule = [{"column": "kiraci", "value": "${tenant}"}]
    return AccessScope(
        actor=f"key-{tenant}",
        tenant=tenant,
        policy=build_policy({"musteriler": rule, "islemler": rule}, caller={"tenant": tenant}),
        masking={SOURCE: MASKING},
        masked=True,
    )


def unruled() -> AccessScope:
    """The same caller with the rules taken away: what a violation looks like, for the tests."""
    return replace(caller(), policy=build_policy({}, caller={}), masked=False)
