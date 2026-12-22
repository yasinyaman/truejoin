"""Truejoin's approved catalog in discovery: its verified links and its names, nothing of a draft."""

from __future__ import annotations

import dataclasses
import datetime as dt
from typing import Any

from tests.dashboards.support import ENGINE_OF, KeysHidden, WorldGateway, load_world
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.application.dashboards.auto import catalog_names
from truejoin.application.dashboards.discovery import Survey, survey
from truejoin.application.dashboards.drafting import draft, offered_breakdowns
from truejoin.application.dashboards.linking import open_columns, with_catalog
from truejoin.domain.catalog.catalog import (
    CatalogStatus,
    ColumnCatalogEntry,
    DatabaseCatalog,
    RelationshipInfo,
    TableCatalogEntry,
    TableReviewStatus,
    relationship_edges,
)
from truejoin.domain.catalog.localized import LocalizedText

PATTERN = builtin_patterns()["transactions"]
TODAY = dt.date(2026, 12, 20)


def catalog(
    *,
    to: str = "crm_team",
    column: str = "team_id",
    verified: bool | None = True,
    status: CatalogStatus = CatalogStatus.approved,
    reviewed: TableReviewStatus = TableReviewStatus.approved,
) -> DatabaseCatalog:
    """The Odoo world's catalog as a reviewer left it: sale_order.team_id, which the
    database here does not declare (``OneKeyHidden``), is a sales team; teams have a name."""
    return DatabaseCatalog(
        database_name="erp",
        status=status,
        tables={
            "sale_order": TableCatalogEntry(
                table_name="sale_order",
                columns=[ColumnCatalogEntry(name="id", data_type="integer", is_primary_key=True)],
                relationships=[
                    RelationshipInfo(
                        source_column=column,
                        target_table=to,
                        target_column="id",
                        relationship_type="many-to-one",
                        verified=verified,
                    )
                ],
                review_status=reviewed,
            ),
            to: TableCatalogEntry(
                table_name=to,
                human_name=LocalizedText(texts={"tr": "Satış ekibi", "en": "Sales team"}),
                columns=[ColumnCatalogEntry(name="id", data_type="integer", is_primary_key=True)],
                review_status=reviewed,
            ),
        },
    )


class OneKeyHidden:
    """The world's profiler, keeping quiet about the one key sale_order.team_id."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def profile(self, table: str) -> Any:
        found = await self._inner.profile(table)
        if table != "sale_order":
            return found
        kept = tuple(r for r in found.references if r.column != "team_id")
        return dataclasses.replace(found, references=kept)


async def surveyed() -> tuple[Any, Survey]:
    world = load_world("odoo")
    gateway = WorldGateway(world)
    profiler = SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote)
    hiding = OneKeyHidden(profiler)
    return hiding, await survey(hiding)


async def test_a_verified_link_the_database_does_not_declare_is_taken_and_checked() -> None:
    profiler, found = await surveyed()
    assert not [r for r in found.profiles["sale_order"].references if r.column == "team_id"]

    added = await with_catalog(profiler, found, relationship_edges("erp", catalog()))

    assert added.taken == ("sale_order.team_id -> crm_team.id",) and added.refused == ()
    (reference,) = [
        r for r in added.found.profiles["sale_order"].references if r.column == "team_id"
    ]
    assert reference.catalogued and not reference.declared and not reference.confirmed
    # What the database declares is left as it says.
    declared = found.profiles["sale_order"].references
    assert added.found.profiles["sale_order"].references[: len(declared)] == declared


async def test_a_link_the_data_here_does_not_bear_out_is_refused() -> None:
    profiler, found = await surveyed()
    added = await with_catalog(profiler, found, relationship_edges("erp", catalog(column="id")))
    assert added.taken == ()
    assert added.refused == ("sale_order.id -> crm_team.id",)
    assert added.found.profiles == found.profiles


async def test_the_breakdown_it_opens_rests_on_the_catalog_and_has_its_name() -> None:
    profiler, found = await surveyed()
    added = await with_catalog(profiler, found, relationship_edges("erp", catalog()))
    made = await draft(
        profiler, added.found, added.found.candidates[0], pattern=PATTERN, dialect="postgres",
        today=TODAY, compiler=SqlglotDatasetCompiler(), names=catalog_names(catalog(), ["tr"]),
    )  # fmt: skip
    offered = {b.title: b for b in offered_breakdowns(made.breakdowns)}
    assert "Satış ekibi" in offered
    assert offered["Satış ekibi"].evidence == "catalog"
    (join,) = [j for j in offered["Satış ekibi"].joins if j["table"] == "crm_team"]
    assert join["evidence"]["source"] == "catalog"

    alone = await draft(
        profiler, found, found.candidates[0], pattern=PATTERN, dialect="postgres", today=TODAY,
        compiler=SqlglotDatasetCompiler(),
    )  # fmt: skip
    assert not [b for b in alone.breakdowns if any(j["table"] == "crm_team" for j in b.joins)]


async def test_one_link_from_the_catalog_leaves_the_others_to_be_asked() -> None:
    world = load_world("odoo")
    gateway = WorldGateway(world)
    profiler = KeysHidden(SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote))
    found = await survey(profiler)
    lines = next(c for c in found.candidates if c.table == "sale_order_line")

    def columns(questions: list[Any]) -> set[tuple[str, str]]:
        return {(c.of, c.link[0]) for q in questions for c in q.choices}

    before = columns(await open_columns(profiler, found, lines))
    assert lines.document is not None and ("sale_order", "team_id") in before
    added = await with_catalog(profiler, found, relationship_edges("erp", catalog()))
    after = columns(await open_columns(profiler, added.found, lines))
    assert {c for c in before if c[0] == "sale_order"} - after == {("sale_order", "team_id")}

    # Left open, what the names say is supposed beside it as it is without a catalog.
    async def tables(survey: Survey) -> set[str]:
        made = await draft(
            profiler, survey, lines, pattern=PATTERN, dialect="postgres", today=TODAY,
            compiler=SqlglotDatasetCompiler(),
        )  # fmt: skip
        return {str(j["table"]) for b in made.breakdowns for j in b.joins}

    assert await tables(found) - await tables(added.found) == set()


def test_names_come_from_an_approved_catalog_in_the_first_language_it_has() -> None:
    assert catalog_names(catalog(), ["tr", "en"]) == {"crm_team": "Satış ekibi"}
    assert catalog_names(catalog(), ["de", "en"]) == {"crm_team": "Sales team"}
    assert catalog_names(catalog(), ["de"]) == {}
    assert catalog_names(catalog(status=CatalogStatus.draft), ["tr"]) == {}
    assert catalog_names(catalog(reviewed=TableReviewStatus.pending), ["tr"]) == {}
    assert catalog_names(None, ["tr"]) == {}


async def test_nothing_of_a_draft_or_of_an_unchecked_link_is_read() -> None:
    profiler, found = await surveyed()
    for unread in (
        catalog(status=CatalogStatus.draft),
        catalog(verified=None),
        catalog(verified=False),
    ):
        added = await with_catalog(profiler, found, relationship_edges("erp", unread))
        assert added.taken == () and added.found.profiles == found.profiles
