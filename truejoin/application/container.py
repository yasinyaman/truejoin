"""The application's wired object graph (built by `infrastructure.bootstrap`).

Inbound adapters (HTTP, CLI) receive a `Container` and never construct
outbound adapters themselves; everything they need is a port or a service.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from truejoin.application.access_keys import AccessKeyService
from truejoin.application.catalog.catalog_analysis import CatalogAnalysisService
from truejoin.application.catalog.catalog_export import CatalogExportService
from truejoin.application.catalog.catalog_review import CatalogReviewService
from truejoin.application.catalog.history_mining import HistoryMiningService
from truejoin.application.catalog.pipeline import PipelineService
from truejoin.application.dashboards.service import Dashboards
from truejoin.application.databases import DatabaseService
from truejoin.application.flows.service import Flows
from truejoin.application.local_users import LocalUsers
from truejoin.application.olap.app import FusionApp
from truejoin.application.settings import DatabaseConfig, Settings
from truejoin.application.settings_service import SettingsService
from truejoin.ports.audit import AuditReader, AuditSink, NullAuditSink
from truejoin.ports.catalog_repository import CatalogRepository
from truejoin.ports.database import DatabaseGateway, DatabaseGatewayFactory
from truejoin.ports.query_history import ExpressionChecker
from truejoin.ports.semantic_import import SemanticModelReader
from truejoin.ports.sql_policy import SqlAnalyzer, SqlValidator
from truejoin.ports.text_generation import TextGenerator

AnalysisFactory = Callable[[DatabaseGateway, DatabaseConfig, TextGenerator], CatalogAnalysisService]
MiningFactory = Callable[[DatabaseGateway, DatabaseConfig, TextGenerator], HistoryMiningService]


@dataclass(frozen=True)
class Container:
    """Services and port implementations for one configuration."""

    settings: Settings
    repository: CatalogRepository
    review: CatalogReviewService
    export: CatalogExportService
    gateway_factory: DatabaseGatewayFactory
    text_generator_factory: Callable[[], TextGenerator]
    analysis_factory: AnalysisFactory
    #: The model for work that needs no judgement (``llm.non_reasoning``).
    #: None when that slot is not configured: the reasoning model does it.
    light_generator_factory: Callable[[], TextGenerator] | None = None
    #: Builds the query-history miner for a connected gateway. None = this
    #: build cannot mine (no miner was wired).
    mining_factory: MiningFactory | None = None
    #: Where data-access events go. Built by the composition root, because an
    #: inbound adapter may not reach for an outbound one itself.
    audit: AuditSink = field(default_factory=NullAuditSink)
    #: Reads the trail back. None = nothing to read (auditing off, or no file).
    audit_reader: AuditReader | None = None
    #: Checks a measure a reviewer writes. None = measures cannot be written by hand.
    expressions: ExpressionChecker | None = None
    #: The engine's guardrails and table extraction, for a saved example's SQL.
    sql_validator: SqlValidator | None = None
    sql_analyzer: SqlAnalyzer | None = None
    #: (SQL, database type) -> keyed digest of its shape; None = audit.sql_fingerprint off.
    sql_fingerprint: Callable[[str, str], str] | None = None
    #: Readers of semantic models written for other tools, by format (ossie, metricflow).
    semantic_readers: dict[str, SemanticModelReader] = field(default_factory=dict)
    #: The keys handed out from the console. None = no ``auth.key_store``.
    access_keys: AccessKeyService | None = None
    #: The users made from the console. None = no ``auth.users``.
    local_users: LocalUsers | None = None
    #: The databases added from the console. None = no ``database_store.path``.
    databases: DatabaseService | None = None
    #: The settings changed from the console. None = no ``settings_store.path``.
    settings_service: SettingsService | None = None
    #: Profiles, their checks and publishing. None = this build has no dashboards.
    dashboards: Dashboards | None = None
    #: Certified flows and their figures. None = this build has no flows.
    flows: Flows | None = None
    #: Builds the OLAP side for an ``APP_ENV`` (loop thread, DuckDB, one source
    #: per database). The caller closes what it returns. None = no OLAP side.
    olap_factory: Callable[[str], FusionApp] | None = None

    def database(self, name: str) -> DatabaseConfig:
        """Configuration of the database called `name` (404-style error if unknown)."""
        return self.settings.database(name)

    @asynccontextmanager
    async def open_gateway(self, db_config: DatabaseConfig) -> AsyncIterator[DatabaseGateway]:
        """Create, connect and finally disconnect a gateway for `db_config`."""
        gateway = self.gateway_factory.create(db_config)
        await gateway.connect()
        try:
            yield gateway
        finally:
            await gateway.disconnect()

    @asynccontextmanager
    async def open_analysis(
        self, db_name: str, *, gateway: DatabaseGateway | None = None
    ) -> AsyncIterator[CatalogAnalysisService]:
        """Yield an analysis service for `db_name`.

        A `gateway` passed in is reused (and not closed); otherwise one is
        opened for the duration. The text generator is always created and
        closed here.

        Raises:
            DatabaseNotConfiguredError: If `db_name` is not configured.
        """
        db_config = self.database(db_name)
        if gateway is None:
            async with (
                self.open_gateway(db_config) as owned,
                self._analysis(owned, db_config) as analysis,
            ):
                yield analysis
        else:
            async with self._analysis(gateway, db_config) as analysis:
                yield analysis

    @asynccontextmanager
    async def _analysis(
        self, gateway: DatabaseGateway, db_config: DatabaseConfig
    ) -> AsyncIterator[CatalogAnalysisService]:
        text_generator = self.text_generator_factory()
        light = self.light_generator_factory() if self.light_generator_factory else None
        try:
            analysis = self.analysis_factory(gateway, db_config, text_generator)
            analysis.light_generator = light
            yield analysis
        finally:
            await text_generator.close()
            if light is not None:
                await light.close()

    @asynccontextmanager
    async def open_model(self) -> AsyncIterator[TextGenerator]:
        """Yield the model catalogs are analysed with, closed after."""
        generator = self.text_generator_factory()
        try:
            yield generator
        finally:
            await generator.close()

    @asynccontextmanager
    async def open_light_model(self) -> AsyncIterator[TextGenerator]:
        """Yield the model for small jobs (the light one when configured), closed after."""
        generator = (self.light_generator_factory or self.text_generator_factory)()
        try:
            yield generator
        finally:
            await generator.close()

    @asynccontextmanager
    async def open_mining(self, db_name: str) -> AsyncIterator[HistoryMiningService]:
        """Yield a history-mining service for `db_name`, with its own gateway and model.

        Raises:
            DatabaseNotConfiguredError: If `db_name` is not configured.
            RuntimeError: If this container was built without a miner.
        """
        if self.mining_factory is None:
            raise RuntimeError("This build has no query-history miner")
        db_config = self.database(db_name)
        text_generator = self.text_generator_factory()
        try:
            async with self.open_gateway(db_config) as gateway:
                yield self.mining_factory(gateway, db_config, text_generator)
        finally:
            await text_generator.close()

    def pipeline(self) -> PipelineService:
        """Pipeline service bound to this container."""
        return PipelineService(
            settings=self.settings,
            analysis_opener=self.open_analysis,
            export=self.export,
        )
