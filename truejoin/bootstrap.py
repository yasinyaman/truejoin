"""Composition root: the only module that knows both the application and the adapters.

Three parts, one per origin, in one place:

- the gateway and catalog side (``build_container``; Warp),
- the OLAP side (``build_app`` for the SDK, ``build_olap`` for the server; Fusion),
- the generic OpenAPI -> MCP converter (``convert_to_mcp``, ``parse_spec``; Stargate).

Every dependency can be overridden (tests inject fakes).
"""

from __future__ import annotations

import logging
import os
import secrets
import time
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import Any

from truejoin.adapters.outbound.audit import JsonlAuditReader, LoggingAuditSink
from truejoin.adapters.outbound.audit.log_sink import FanOutAuditSink
from truejoin.adapters.outbound.catalog_store.file_store import CatalogFileStore
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.dashboards.profile_files import read_profile, write_profile
from truejoin.adapters.outbound.dashboards.profile_store import FileProfileStore
from truejoin.adapters.outbound.database_store.encrypted_json import (
    DatabaseStoreKeyError,
    EncryptedJsonDatabaseStore,
    fernet_of,
)
from truejoin.adapters.outbound.db.comment_reader import CommentReader
from truejoin.adapters.outbound.db.dialect import dialect_or_generic
from truejoin.adapters.outbound.db.factory import DatabaseFactory
from truejoin.adapters.outbound.db.history import QueryHistoryReader
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.adapters.outbound.db.sample_reader import SampleReader
from truejoin.adapters.outbound.export.registry import default_exporters
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
from truejoin.adapters.outbound.key_store.json_file import JsonFileKeyStore
from truejoin.adapters.outbound.llm.providers import LLMClient
from truejoin.adapters.outbound.mcp_gateway.json_server_repository import JsonServerRepository
from truejoin.adapters.outbound.mcp_gateway.parsers.manual import ManualParser
from truejoin.adapters.outbound.mcp_gateway.parsers.openapi import OpenAPIParser
from truejoin.adapters.outbound.mcp_gateway.parsers.postman import PostmanParser
from truejoin.adapters.outbound.mcp_gateway.spec_loader import default_spec_loader
from truejoin.adapters.outbound.settings_store.encrypted_json import EncryptedJsonSettingsStore
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.sqlglot_expressions import SqlglotExpressionMiner
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.adapters.outbound.sqlglot_policy import SqlglotAnalyzer, SqlglotValidator
from truejoin.adapters.outbound.superset.bundle import SupersetWriter
from truejoin.adapters.outbound.superset.client import SupersetHost
from truejoin.adapters.outbound.user_store.json_file import JsonFileUserStore
from truejoin.application.access_keys import AccessKeyService
from truejoin.application.catalog.catalog_analysis import CatalogAnalysisService
from truejoin.application.catalog.catalog_export import CatalogExportService
from truejoin.application.catalog.catalog_review import CatalogReviewService
from truejoin.application.catalog.cross_reference import CrossReferenceService
from truejoin.application.catalog.history_mining import HistoryMiningService
from truejoin.application.container import AnalysisFactory, Container, MiningFactory
from truejoin.application.dashboards.service import Dashboards
from truejoin.application.databases import DatabaseService
from truejoin.application.flows.service import Flows
from truejoin.application.local_users import LocalUsers
from truejoin.application.mcpgen.convert import ConversionService, ParserRegistry
from truejoin.application.olap.app import FusionApp
from truejoin.application.olap.backup import BackupService
from truejoin.application.olap.planner import FetchPlanner
from truejoin.application.olap.query import QueryService
from truejoin.application.olap.semantic import SemanticService
from truejoin.application.olap.settings import Settings
from truejoin.application.olap.sources import SourceService
from truejoin.application.olap.tools import ToolService
from truejoin.application.olap.views import MaterializedViewService
from truejoin.application.settings import DatabaseConfig, legacy_env_overlay
from truejoin.application.settings import Settings as AppSettings
from truejoin.application.settings_service import SettingsMisfitError, SettingsService
from truejoin.domain.gateway.errors import ConfigurationError
from truejoin.domain.governance.access import PSEUDONYM_FUNCTION
from truejoin.domain.governance.masking import mask_value
from truejoin.domain.mcp.api import HTTPMethod, UnifiedAPISchema
from truejoin.domain.mcp.mcp import MCPConversionResult
from truejoin.domain.olap.catalog import SchemaCatalog
from truejoin.ports.analytics_store import AnalyticsStore
from truejoin.ports.audit import AuditSink, NullAuditSink
from truejoin.ports.cache import QueryCache
from truejoin.ports.catalog_repository import CatalogRepository
from truejoin.ports.chat_model import ChatModel
from truejoin.ports.data_source import DatabaseDiscovery, SourceFactory
from truejoin.ports.database import DatabaseGateway, DatabaseGatewayFactory
from truejoin.ports.scheduler import Scheduler
from truejoin.ports.semantic_compiler import SemanticCompiler
from truejoin.ports.server_repository import ServerDefinitionRepository
from truejoin.ports.spec_loader import SpecSource
from truejoin.ports.spec_parser import SpecParser
from truejoin.ports.sql_policy import SqlAnalyzer, SqlValidator
from truejoin.ports.text_generation import TextGenerator

logger = logging.getLogger(__name__)


# -- gateway and catalog (Warp) ------------------------------------------------


def build_repository(settings: AppSettings) -> CatalogFileStore:
    """File store configured from `settings.catalog`."""
    return CatalogFileStore(
        settings.settings.catalog.storage_path,
        default_format=settings.settings.catalog.default_format,
    )


def build_export_service() -> CatalogExportService:
    """Export service over the default exporter registry."""
    return CatalogExportService(default_exporters())


def reader_schema(gateway: DatabaseGateway, db_config: DatabaseConfig) -> str:
    """The schema the readers (comments, samples, history) look in.

    The gateway's own, once it resolved one: an Oracle schema is the session
    user, not the service name a config gives as its database.
    """
    resolved = getattr(gateway, "introspection_schema", None)
    if isinstance(resolved, str) and resolved:
        return resolved
    return dialect_or_generic(db_config.type).default_schema(db_config.database, db_config.options)


def build_analysis_service(
    *,
    settings: AppSettings,
    gateway: DatabaseGateway,
    db_config: DatabaseConfig,
    text_generator: TextGenerator,
    repository: CatalogRepository,
) -> CatalogAnalysisService:
    """Wire readers, review and cross-reference around a connected gateway."""
    dialect = dialect_or_generic(db_config.type)
    schema = reader_schema(gateway, db_config)
    cross_reference = (
        CrossReferenceService(repository, exclude_db=db_config.name)
        if settings.settings.catalog.auto_cross_reference
        else None
    )
    return CatalogAnalysisService(
        gateway=gateway,
        config=settings,
        text_generator=text_generator,
        comments=CommentReader(
            gateway, db_type=dialect, schema=schema, database=db_config.database
        ),
        samples=SampleReader(gateway, db_type=dialect, schema=schema),
        review=CatalogReviewService(repository),
        cross_reference=cross_reference,
        db_type=db_config.type,
        database_name=db_config.name,
        included_tables=db_config.included_tables,
    )


def build_container(
    settings: AppSettings,
    *,
    repository: CatalogRepository | None = None,
    gateway_factory: DatabaseGatewayFactory | None = None,
    text_generator_factory: Callable[[], TextGenerator] | None = None,
    analysis_factory: AnalysisFactory | None = None,
    mining_factory: MiningFactory | None = None,
    chat_model_factory: ChatModelFactory | None = None,
) -> Container:
    """Wire the default adapters; any of them can be replaced (tests, embedding).

    Raises:
        ConfigurationError: A console store cannot be read, or its settings do not fit the
            file's: nothing is ever built on less than the console holds.
    """
    gateways = gateway_factory or DatabaseFactory()
    settings_service = _settings_service(settings)
    if settings_service is not None:
        settings = _with_the_consoles(settings_service)
    databases = _databases(settings, gateways)
    managed: frozenset[str] = frozenset()
    if databases is not None:
        stored = [DatabaseConfig(**db.connection()) for db in databases.all()]
        managed = frozenset(db.name for db in stored)
        # A copy: the caller's settings keep only what its file says.
        settings = settings.model_copy(update={"databases": [*settings.databases, *stored]})
    repo = repository if repository is not None else build_repository(settings)
    text_generators = text_generator_factory or (lambda: LLMClient.from_config(settings))
    # A second client only when the slot names a model of its own, and never
    # behind a factory the caller supplied (a test's fake stands for both).
    light = (
        (lambda: LLMClient.from_config(settings, "non_reasoning"))
        if text_generator_factory is None and settings.settings.llm.non_reasoning is not None
        else None
    )

    def default_analysis(
        gateway: DatabaseGateway, db_config: DatabaseConfig, text_generator: TextGenerator
    ) -> CatalogAnalysisService:
        return build_analysis_service(
            settings=settings,
            gateway=gateway,
            db_config=db_config,
            text_generator=text_generator,
            repository=repo,
        )

    def default_mining(
        gateway: DatabaseGateway, db_config: DatabaseConfig, text_generator: TextGenerator
    ) -> HistoryMiningService:
        dialect = dialect_or_generic(db_config.type)
        return HistoryMiningService(
            history=QueryHistoryReader(
                gateway,
                db_type=dialect,
                schema=reader_schema(gateway, db_config),
                database=db_config.database,
            ),
            miner=SqlglotExpressionMiner(),
            text_generator=text_generator,
            review=CatalogReviewService(repo),
            db_type=dialect.name,
            database_name=db_config.name,
            language=settings.settings.i18n.default_language,
        )

    audit = _audit_sink(settings)
    return Container(
        settings=settings,
        repository=repo,
        review=CatalogReviewService(repo),
        export=build_export_service(),
        gateway_factory=gateways,
        text_generator_factory=text_generators,
        light_generator_factory=light,
        analysis_factory=analysis_factory or default_analysis,
        mining_factory=mining_factory or default_mining,
        audit=audit,
        expressions=SqlglotExpressionMiner(),
        sql_validator=SqlglotValidator(),
        sql_analyzer=SqlglotAnalyzer(),
        sql_fingerprint=sql_fingerprinter(settings),
        semantic_readers=_semantic_readers(),
        dashboards=_dashboards(settings),
        flows=_flows(settings, gateways),
        audit_reader=(
            JsonlAuditReader(settings.settings.audit.file)
            if settings.settings.audit.enabled and settings.settings.audit.file
            else None
        ),
        olap_factory=(
            partial(
                build_olap,
                settings,
                gateways,
                audit=audit,
                managed=managed,
                chat_model_factory=chat_model_factory,
            )
            if settings.olap.enabled
            else None
        ),
        access_keys=_access_keys(settings),
        local_users=build_local_users(settings),
        databases=databases,
        settings_service=settings_service,
    )


def _settings_service(settings: AppSettings) -> SettingsService | None:
    """The settings changed from the console, when ``settings_store.path`` names a file.

    Raises:
        ConfigurationError: The store is set but its key is not in the environment.
    """
    config = settings.settings.settings_store
    if not config.path:
        return None
    try:
        store = EncryptedJsonSettingsStore(config.path, os.environ.get(config.key_env, ""))
    except DatabaseStoreKeyError as e:
        raise ConfigurationError(
            f"settings_store.path is set but {config.key_env} holds no usable key ({e})"
        ) from e
    return SettingsService(store, settings)


def _with_the_consoles(service: SettingsService) -> AppSettings:
    """The file's settings with the console's over them.

    Raises:
        ConfigurationError: They do not fit together, or the store does not decrypt.
    """
    try:
        return service.merged()
    except SettingsMisfitError as e:
        why = e.refusal
    except DatabaseStoreKeyError as e:
        why = f"the settings kept from the console cannot be read: {e}"
    # Out of the handler: whoever prints this error's traceback prints this one alone.
    raise ConfigurationError(why)


def console_settings_misfit(settings: AppSettings) -> str:
    """How the console's settings do not fit ``settings`` (the file's), or "".

    For a command that reads the file alone and needs no key: a store that cannot be
    read here says nothing about the fit, and is "" too.
    """
    try:
        service = _settings_service(settings)
        if service is not None:
            service.merged()
    except SettingsMisfitError as e:
        return e.refusal
    except (ConfigurationError, DatabaseStoreKeyError):
        pass
    return ""


def settings_to_run(settings: AppSettings) -> tuple[AppSettings, list[str] | None]:
    """What the server runs on over ``settings`` (the file's), and what the console decided.

    The same settings ``build_container`` gives a container, without building one (the
    databases added from the console are not in them). None: there is no store.

    Raises:
        ConfigurationError: The store cannot be read, or its settings do not fit.
    """
    service = _settings_service(settings)
    if service is None:
        return settings, None
    return _with_the_consoles(service), service.in_force()


def _databases(settings: AppSettings, gateways: DatabaseGatewayFactory) -> DatabaseService | None:
    """The databases added from the console, when ``database_store.path`` names a file.

    Raises:
        ConfigurationError: The store is set but its key is not in the environment.
    """
    config = settings.settings.database_store
    if not config.path:
        return None
    key = os.environ.get(config.key_env, "")
    try:
        store = EncryptedJsonDatabaseStore(config.path, key)
    except DatabaseStoreKeyError as e:
        raise ConfigurationError(
            f"database_store.path is set but {config.key_env} holds no usable key ({e}); "
            "generate one with "
            "`python -c 'from cryptography.fernet import Fernet; "
            "print(Fernet.generate_key().decode())'`"
        ) from e
    return DatabaseService(
        store,
        configured=[db.name for db in settings.databases],
        supported_types=gateways.get_supported_types(),
    )


def _access_keys(settings: AppSettings) -> AccessKeyService | None:
    """The handed-out keys, when ``auth.key_store`` names a file for them."""
    auth = settings.settings.auth
    if not auth.key_store:
        return None
    return AccessKeyService(
        JsonFileKeyStore(auth.key_store), reserved=[key.name for key in auth.api_keys]
    )


def store_key_problems(settings: AppSettings) -> list[str]:
    """Why the console's stores could not open their key: the server would refuse to start.

    The same check ``_settings_service`` and ``_databases`` make at startup, without
    opening the files, so ``truejoin config validate`` can say it first.
    """
    problems = []
    for label, config in (
        ("settings_store", settings.settings.settings_store),
        ("database_store", settings.settings.database_store),
    ):
        if not config.path:
            continue
        try:
            fernet_of(os.environ.get(config.key_env, ""))
        except DatabaseStoreKeyError as e:
            problems.append(
                f"{label}.path is set but {config.key_env} holds no usable key ({e}); "
                "the server would refuse to start"
            )
    return problems


def build_local_users(settings: AppSettings) -> LocalUsers | None:
    """The users made from the console, when ``auth.users`` names a file for them."""
    auth = settings.settings.auth
    if auth.users is None:
        return None
    return LocalUsers(
        JsonFileUserStore(auth.users.store),
        auth.users,
        reserved=[key.name for key in auth.api_keys],
    )


def _semantic_readers() -> dict[str, Any]:
    """The formats ``catalog import`` reads besides Truejoin's own."""
    from truejoin.adapters.outbound.export.metricflow_import import MetricFlowReader
    from truejoin.adapters.outbound.export.ossie_import import OssieReader

    return {"ossie": OssieReader(), "metricflow": MetricFlowReader()}


_FINGERPRINT_KEYS: dict[str, bytes] = {}


def sql_fingerprinter(settings: AppSettings) -> Callable[[str, str], str] | None:
    """(SQL, the dialect or database type it is in) -> keyed digest of its shape.

    None while ``audit.sql_fingerprint`` is off. The key is derived from
    ``TRUEJOIN_SECRET_KEY``; without it, from a key that lasts this process
    only (production refuses that), so fingerprints still match within a run.
    """
    if not (settings.settings.audit.enabled and settings.settings.audit.sql_fingerprint):
        return None
    from truejoin.adapters.outbound.sqlglot_expressions import DIALECTS
    from truejoin.domain.governance.audit import fingerprint_key, sql_fingerprint

    secret = os.environ.get("TRUEJOIN_SECRET_KEY", "")
    if not secret and "" not in _FINGERPRINT_KEYS:
        logger.warning(
            "audit.sql_fingerprint without TRUEJOIN_SECRET_KEY: fingerprints match "
            "only until this process ends"
        )
        _FINGERPRINT_KEYS[""] = secrets.token_bytes(32)
    key = fingerprint_key(secret) if secret else _FINGERPRINT_KEYS[""]
    analyzer = SqlglotAnalyzer()

    # Every database type the factory takes, as sqlglot names its dialect.
    dialects = {**DIALECTS, "postgres": "postgres", "mariadb": "mysql", "sqlserver": "tsql"}

    def fingerprint(sql: str, dialect: str) -> str:
        read = dialects.get(
            dialect.lower(), "duckdb" if dialect.lower() == "odbc" else dialect.lower()
        )
        return sql_fingerprint(analyzer.fingerprint_shape(sql, read), key)

    return fingerprint


def _audit_sink(settings: AppSettings) -> AuditSink:
    """The audit sink for this configuration (a no-op when auditing is off).

    With ``audit.syslog`` every event also goes to that receiver; the sink then
    holds a connection and a thread, closed by whoever owns the container.
    """
    config = settings.settings.audit
    if not config.enabled:
        return NullAuditSink()
    trail = LoggingAuditSink(config.file, filter_columns=config.log_filter_columns)
    syslog = config.syslog
    if syslog is None:
        return trail
    from truejoin import __version__
    from truejoin.adapters.outbound.audit.syslog_sink import SyslogAuditSink

    siem = SyslogAuditSink(
        syslog.host,
        syslog.resolved_port,
        protocol=syslog.protocol,
        fmt=syslog.format,
        facility=syslog.facility,
        app_name=syslog.app_name,
        ca_file=syslog.ca_file,
        queue_size=syslog.queue_size,
        version=__version__,
        filter_columns=config.log_filter_columns,
    )
    return FanOutAuditSink([trail, siem])


# -- OLAP (Fusion) -------------------------------------------------------------


def build_app(
    settings: Settings | None = None,
    *,
    store: AnalyticsStore | None = None,
    cache: QueryCache | None = None,
    scheduler: Scheduler | None = None,
    source_factory: SourceFactory | None = None,
    validator: SqlValidator | None = None,
    analyzer: SqlAnalyzer | None = None,
    semantic_compiler: SemanticCompiler | None = None,
    clock: Callable[[], float] = time.time,
    audit: AuditSink | None = None,
) -> FusionApp:
    """Build a ready-to-use FusionApp from ``settings`` (defaults: DuckDB in-memory,
    in-process cache, threading scheduler, Warp source registry)."""
    settings = settings or Settings()

    if store is None:
        from truejoin.adapters.outbound.duckdb_store import DuckDBStore

        store = DuckDBStore(
            database=settings.database,
            threads=settings.threads,
            memory_limit=settings.memory_limit,
            external_access=settings.external_access,
            max_temp_directory_size=settings.max_temp_directory_size or None,
            temp_directory=settings.temp_directory or None,
        )
    if cache is None:
        from truejoin.adapters.outbound.memory_cache import MemoryQueryCache

        cache = MemoryQueryCache(
            max_entries=settings.cache_max_entries, default_ttl=settings.cache_ttl
        )
    if scheduler is None:
        from truejoin.adapters.outbound.threading_scheduler import ThreadingScheduler

        scheduler = ThreadingScheduler()
    if validator is None or analyzer is None:
        from truejoin.adapters.outbound.sqlglot_policy import SqlglotAnalyzer, SqlglotValidator

        validator = validator or SqlglotValidator()
        analyzer = analyzer or SqlglotAnalyzer()
    if semantic_compiler is None:
        from truejoin.adapters.outbound.sqlglot_semantic import SqlglotSemanticCompiler

        semantic_compiler = SqlglotSemanticCompiler()
    if source_factory is None:
        from truejoin.adapters.outbound.registry import default_registry

        source_factory = default_registry(settings.warp_http_defaults()).create

    catalog = SchemaCatalog()
    policy = settings.policy()
    planner = FetchPlanner(catalog, analyzer, policy, clock)
    sources = SourceService(
        catalog,
        store,
        source_factory,
        max_ingest_rows=settings.max_ingest_rows,
        scheduler=scheduler,
        policy=policy,
        clock=clock,
        refresh_config=settings.refresh_specs(),
        # Refreshed data and rebuilt views change what a query returns, so
        # anything cached from before must go.
        on_data_changed=cache.clear,
    )
    from truejoin.adapters.outbound.sqlglot_access import SqlglotAccessRewriter
    from truejoin.adapters.outbound.sqlglot_grounder import SqlglotGrounder

    query = QueryService(
        validator,
        analyzer,
        planner,
        cache,
        store,
        sources,
        catalog=catalog,
        access=SqlglotAccessRewriter(),
        audit=audit,
        grounder=SqlglotGrounder(),
        grounding=settings.grounding,
    )
    views = MaterializedViewService(
        store,
        validator,
        planner,
        sources,
        scheduler,
        clock,
        on_data_changed=cache.clear,
        ground=query.ground,
    )
    backup = BackupService(
        store,
        settings.backup_path,
        interval=settings.backup_interval,
        retention_days=settings.backup_retention_days,
        enabled=settings.backup_enabled,
        scheduler=scheduler,
        clock=clock,
    )
    semantic = SemanticService(catalog, query, semantic_compiler, settings.semantic_models())
    tools = ToolService(
        query,
        sources,
        views,
        store,
        catalog,
        cache,
        planner,
        analyzer,
        semantic=semantic,
        audit=audit,
    )

    return FusionApp(
        settings=settings,
        catalog=catalog,
        store=store,
        cache=cache,
        scheduler=scheduler,
        sources=sources,
        query=query,
        views=views,
        backup=backup,
        semantic=semantic,
        tools=tools,
    )


def default_discovery(settings: Settings | None = None) -> DatabaseDiscovery:
    """The Warp database-discovery adapter (used by the CLIs for --auto-discover).

    With ``settings`` the Warp API key and header are applied to the probe.
    """
    from truejoin.adapters.outbound.warp_http.discovery import WarpDiscovery

    if settings is None:
        return WarpDiscovery()
    return WarpDiscovery(
        api_key=settings.warp_api_key or None, api_key_header=settings.warp_api_key_header
    )


def load_settings(
    config_path: str | None = None, environ: Mapping[str, str] | None = None
) -> AppSettings:
    """The YAML config with the pre-1.0 ``FUSION_*``/``WARP_*`` variables applied on top."""
    from truejoin.adapters.outbound.yaml_config import load_config

    return legacy_env_overlay(load_config(config_path), os.environ if environ is None else environ)


#: Builds the model the assistant talks to, from the settings and its slot's name.
ChatModelFactory = Callable[[AppSettings, str], ChatModel]


def assistant_problem(settings: AppSettings) -> str:
    """Why an assistant that is turned on would not answer, or "" (off, or it would)."""
    from truejoin.adapters.outbound.llm.providers import LLMClient
    from truejoin.domain.gateway.errors import LLMError

    config = settings.olap.assistant
    if not config.enabled:
        return ""
    if not settings.olap.enabled:
        return "olap.assistant is on but olap.enabled is false: there is nothing for it to ask"
    try:
        LLMClient.from_config(settings, config.slot)
    except LLMError as e:
        return f"olap.assistant is on but no model can be built: {e.message}"
    return ""


def _wire_assistant(
    fusion: FusionApp,
    settings: AppSettings,
    loop: Any,
    audit: AuditSink | None,
    chat_model_factory: ChatModelFactory | None,
) -> None:
    """Give the engine its assistant when ``olap.assistant`` is on and a model can be built.

    With no usable model the server still starts: the route says why, as a
    question the vocabulary cannot read is refused when no model can write SQL.
    """
    from truejoin.adapters.outbound.llm.providers import LLMClient
    from truejoin.application.olap.assistant import AssistantService
    from truejoin.application.olap.tool_schemas import assistant_tools
    from truejoin.domain.gateway.errors import LLMError
    from truejoin.domain.governance.masking import MaskingPolicy
    from truejoin.domain.olap.assistant import (
        AssistantLimits,
        ChatMessage,
        ModelTurn,
        ToolSpec,
    )

    config = settings.olap.assistant
    if not config.enabled:
        return
    slot = settings.settings.llm.resolve(config.slot)
    try:
        model: ChatModel = (
            chat_model_factory(settings, config.slot)
            if chat_model_factory is not None
            else LLMClient.from_config(settings, config.slot)
        )
    except LLMError as e:
        fusion.assistant_unavailable = f"The built-in assistant has no model to ask: {e.message}"
        logger.warning("olap.assistant is on but no model can be built (%s)", e.message)
        return

    def chat(
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        allow_tools: bool,
        timeout: float,
    ) -> ModelTurn:
        # A little past the model's own limit, so that its timeout is the one that is said.
        turn = model.chat(messages, tools, allow_tools=allow_tools, timeout=timeout)
        result: ModelTurn = loop.submit(turn, timeout=timeout + 5)
        return result

    tracer = None
    if config.tracing:
        from truejoin.adapters.outbound.tracing.otel import otlp_tracer

        try:
            tracer = otlp_tracer()
        except RuntimeError as e:
            # The assistant still answers; what is missing is said once, here.
            logger.warning("%s", e)
        else:
            fusion.on_close.append(tracer.close)

    masking = settings.settings.masking
    masked_by_default = MaskingPolicy(
        rules=dict(masking.rules),
        by_role={role: dict(rules) for role, rules in masking.by_role.items()},
        exempt_roles=tuple(masking.exempt_roles),
        enabled=masking.enabled,
    ).for_roles(())
    fusion.assistant = AssistantService(
        fusion.tools,
        chat,
        assistant_tools(terms=settings.olap.terms == "on"),
        provider=slot.provider,
        model=slot.model,
        limits=AssistantLimits(
            max_steps=config.max_steps,
            timeout=float(config.timeout),
            history_turns=config.history_turns,
            max_concurrent=config.max_concurrent,
        ),
        audit=audit,
        # Rows sent to a model outside the server are masked as for a caller with
        # no roles, whoever asks. With no masks configured there are none to force.
        mask_everyone=slot.is_cloud_provider and bool(masked_by_default),
        tracer=tracer,
    )
    fusion.assistant_unavailable = ""
    fusion.on_close.insert(0, lambda: loop.submit(model.close(), timeout=10))


def build_olap(
    settings: AppSettings,
    gateway_factory: DatabaseGatewayFactory,
    env: str = "development",
    audit: AuditSink | None = None,
    managed: frozenset[str] = frozenset(),
    chat_model_factory: ChatModelFactory | None = None,
) -> FusionApp:
    """The OLAP side of the one process, connected to every configured database.

    Starts the loop thread that owns the OLAP gateways (their pools are
    separate from the HTTP routes' own, which live on the server's loop) and
    connects one in-process source per database; ``FusionApp.close`` stops it.
    A database in ``managed`` (added from the console) that cannot be reached
    is left out rather than stopping the start.
    """
    from truejoin.adapters.outbound.warp_inproc import GatewayLoop
    from truejoin.domain.olap.identifiers import IDENTIFIER_RE

    fusion_settings = settings.olap.to_fusion_settings(env)
    loop = GatewayLoop().start()
    fusion = build_app(fusion_settings, audit=audit)
    fusion.tools.keep_questions = settings.settings.audit.question_text
    fingerprint = sql_fingerprinter(settings)
    if fingerprint is not None:
        fusion.query.fingerprint = lambda sql: fingerprint(sql, "duckdb")
    fusion.on_close.append(loop.stop)
    writer = None
    if settings.olap.unread_questions == "sql":
        from truejoin.adapters.outbound.llm.providers import LLMClient
        from truejoin.domain.gateway.errors import LLMProviderNotFoundError

        slot = "non_reasoning" if settings.settings.llm.non_reasoning else "reasoning"
        try:
            writer = LLMClient.from_config(settings, slot)
        except LLMProviderNotFoundError as e:
            # The default: with no usable model, such questions are refused as with `refuse`.
            logger.warning(
                "olap.unread_questions is sql but no model can write it (%s): "
                "questions the vocabulary cannot read are refused",
                e,
            )
    if writer is not None:
        client = writer

        def write_sql(prompt: str, system: str) -> str:
            return loop.submit(client.generate(prompt, system_prompt=system), timeout=120)

        fusion.tools.write_sql = write_sql
        # The stored values are samples of the data: the same opt-in as analysis.
        fusion.tools.values_to_model = (
            not settings.settings.llm.resolve(slot).is_cloud_provider
            or settings.settings.analysis.share_samples_with_cloud_llm
        )
        fusion.on_close.insert(0, lambda: loop.submit(client.close(), timeout=10))
    _wire_assistant(fusion, settings, loop, audit, chat_model_factory)
    cfg = settings.settings
    if cfg.masking.hash_secret:
        # The `hash` mask in analytical SQL: the same keyed pseudonym the table
        # routes produce, so a masked join key still joins across both.
        key = cfg.masking.hash_secret.encode("utf-8")
        fusion.store.define_function(PSEUDONYM_FUNCTION, lambda text: mask_value(text, "hash", key))

    def attach(db: DatabaseConfig) -> None:
        fusion.sources.connect(
            db.name,
            {
                "type": "warp",
                # This side only reads: the read-only credentials when there are any.
                "gateway": gateway_factory.create(db.readonly_config() or db),
                "loop": loop,
                "raw_query": cfg.enable_raw_query,
                "raw_query_whitelist": cfg.raw_query_whitelist,
                "excluded_tables": cfg.excluded_tables,
                "included_tables": db.included_tables,
                "batch_size": cfg.export.batch_size,
                "statement_timeout_ms": cfg.export.statement_timeout_ms,
            },
        )

    # Called later from the server's loop for a database added from the console.
    fusion.attach_database = attach
    try:
        for db in settings.databases:
            if not IDENTIFIER_RE.match(db.name):
                logger.warning(
                    "Database '%s' is not offered to OLAP: its name cannot be a SQL schema "
                    "(letters, digits, underscore)",
                    db.name,
                )
                continue
            try:
                attach(db)
            except Exception as e:
                if db.name not in managed:
                    raise
                # One added from the console: the console shows it as not connected.
                logger.error("Could not connect the added database %s to OLAP: %s", db.name, e)
        remote = settings.olap.remote
        if remote.url:
            names = remote.databases or default_discovery(fusion_settings).discover_databases(
                remote.url
            )
            for name in names:
                fusion.sources.connect(
                    name, {"type": "warp-remote", "base_url": remote.url, "database": name}
                )
    except BaseException:
        fusion.close()
        raise
    return fusion


# -- OpenAPI -> MCP converter (Stargate) ---------------------------------------

DEFAULT_PARSERS: tuple[type[SpecParser], ...] = (OpenAPIParser, PostmanParser, ManualParser)

# Mutable registration list (in priority order); appending a parser class here
# makes it available to the default service. Kept for stargate.converter compat.
PARSERS: list[type[SpecParser]] = list(DEFAULT_PARSERS)


def parser_registry() -> ParserRegistry:
    """Registry over PARSERS."""
    return ParserRegistry(PARSERS)


def conversion_service() -> ConversionService:
    """ConversionService with the default loader and parsers."""
    return ConversionService(loader=default_spec_loader(), parsers=parser_registry())


def server_repository() -> ServerDefinitionRepository:
    """Repository owning the server.json layout."""
    return JsonServerRepository()


def convert_to_mcp(
    source: SpecSource,
    base_url: str | None = None,
    format: str | None = None,
    include_deprecated: bool = False,
    filter_tags: list[str] | None = None,
    filter_methods: list[HTTPMethod] | None = None,
    allowed_domains: set[str] | None = None,
) -> MCPConversionResult:
    """Converts REST API definition to MCP Server.

    Args:
        source: API definition source (URL, file path or dict)
        base_url: API base URL (if not in specification)
        format: Force format ("openapi", "postman", "manual")
        include_deprecated: Include deprecated endpoints
        filter_tags: Only include endpoints with these tags
        filter_methods: Only turn these HTTP methods into tools
        allowed_domains: Allowed domains (SSRF protection)

    Returns:
        MCPConversionResult (server, metadata, warnings, errors)

    Raises:
        ValueError: Invalid source or format
        FileNotFoundError: File not found

    Example:
        >>> result = convert_to_mcp("https://petstore3.swagger.io/api/v3/openapi.json")
        >>> print(f"Tools: {len(result.server.tools)}")
        >>> result = convert_to_mcp("./api-spec.yaml")
        >>> result = convert_to_mcp({"openapi": "3.0.0", "info": {...}, "paths": {...}})
    """
    return conversion_service().convert(
        source,
        base_url=base_url,
        format=format,
        include_deprecated=include_deprecated,
        filter_tags=filter_tags,
        filter_methods=filter_methods,
        allowed_domains=allowed_domains,
    )


def parse_spec(
    source: SpecSource,
    format: str | None = None,
    allowed_domains: set[str] | None = None,
) -> UnifiedAPISchema:
    """Parses API specification (without MCP conversion).

    Args:
        source: API definition source (URL, file path or dict)
        format: Force format
        allowed_domains: Allowed domains

    Returns:
        UnifiedAPISchema
    """
    return conversion_service().parse(source, format=format, allowed_domains=allowed_domains)


def detect_format(spec: dict[str, Any]) -> SpecParser | None:
    """Detects specification format and returns an appropriate parser, or None."""
    return parser_registry().detect(spec)


def _profiler_for(settings: AppSettings) -> Callable[[DatabaseGateway, Any], SqlTableProfiler]:
    """What reads the tables of a connected database, for a profile or a flow."""

    def profiler_for(gateway: DatabaseGateway, config: Any) -> SqlTableProfiler:
        return SqlTableProfiler(
            gateway,
            config.type,
            reader_schema(gateway, config),
            pii_patterns=settings.settings.analysis.pii_column_patterns,
        )

    return profiler_for


def _flows(settings: AppSettings, gateways: DatabaseGatewayFactory) -> Flows:
    """Certified flows. ``settings`` is the container's own: its databases change in place."""
    return Flows(
        settings=settings,
        gateways=gateways,
        compiler=SqlglotFlowCompiler(),
        checks=SqlglotFlowCheckCompiler(),
        profiler_for=_profiler_for(settings),
        store=FileFlowStore(settings.settings.flows.storage_path),
        presets=PresetFiles(settings.settings.flows.presets_path),
        read_flow=read_flow,
        write_flow=write_flow,
    )


def _dashboards(settings: AppSettings) -> Dashboards:
    """Profiles and publishing; Superset only when the configuration names one."""
    superset = settings.superset

    def open_superset() -> SupersetHost:
        return SupersetHost(
            superset.url,
            superset.username,
            superset.password,
            provider=superset.provider,
            timeout_seconds=superset.timeout_seconds,
            verify_tls=superset.verify_tls,
        )

    return Dashboards(
        compiler=SqlglotDatasetCompiler(),
        writer=SupersetWriter(),
        patterns=builtin_patterns(),
        read_profile=read_profile,
        write_profile=write_profile,
        host_factory=open_superset if superset.enabled else None,
        connection_for=superset.connection_for,
        profiler_for=_profiler_for(settings),
        store=FileProfileStore(settings.settings.dashboards.storage_path),
    )
