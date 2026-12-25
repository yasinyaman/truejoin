# Architecture Decision Records

These ADRs capture significant architectural and process decisions, following
the lightweight format popularized by Michael Nygard.

| # | Title | Status |
|---|-------|--------|
| [0001](0001-layered-architecture.md) | Layered architecture enforced by import-linter | Superseded by 0007 |
| [0002](0002-fail-safe-production-config.md) | Fail-safe production configuration validation | Accepted |
| [0003](0003-dependency-management.md) | Dependency management: ranges + hashed lockfile | Accepted |
| [0004](0004-llm-sample-data-privacy.md) | LLM sample-data privacy (cloud opt-in + PII masking) | Accepted |
| [0005](0005-ci-quality-gates.md) | CI quality gates: pragmatic, then strict | Accepted |
| [0006](0006-distribution-name.md) | Distribution name vs. the import package | Superseded by [0010](0010-one-package-one-process.md) |
| [0007](0007-hexagonal-architecture.md) | Hexagonal architecture (ports & adapters) | Accepted |
| [0008](0008-dialect-abstraction-and-odbc-adapter.md) | Dialect abstraction and the ODBC (SQL Server) adapter | Accepted |
| [0009](0009-governance.md) | Row security, column masking and the audit trail | Accepted |
| [0010](0010-one-package-one-process.md) | One package, one process | Accepted |
| [0011](0011-sync-async-bridge.md) | The sync/async bridge: one loop thread owns the OLAP side's gateways | Accepted |
| [0012](0012-access-rewrite.md) | Row rules and masks on analytical queries, by rewriting the query | Accepted |
| [0013](0013-certified-gate.md) | Nothing a model wrote is read until a reviewer certifies it | Accepted |
| [0014](0014-built-in-assistant.md) | The built-in assistant is one more caller, not a wider one | Accepted |
| [0015](0015-reported-identifiers.md) | A name outside the strict alphabet is taken only from the database's own catalog | Accepted |
| [0016](0016-discovered-profiles-and-dashboards.md) | Dashboards come from a profile that discovery proposes and a person certifies | Accepted |
| [0017](0017-asked-not-guessed.md) | What the data cannot show about how tables hang together is asked, not guessed | Accepted |
| [0018](0018-flows-from-a-certified-definition.md) | A flow is drawn from a definition that discovery proposes and a person certifies | Accepted |
| [0019](0019-dashboards-from-a-need.md) | A dashboard is drawn from what its reader needs, out of what the data can answer | Accepted |
