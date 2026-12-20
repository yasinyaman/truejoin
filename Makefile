# ===========================================
# truejoin - Makefile
# ===========================================

.PHONY: help install lock dev test test-integration it-up it it-down lint format clean image wheelhouse image-offline smoke demo-up demo-down demo-check dashboard-demo-up dashboard-demo dashboard-demo-check dashboard-demo-down helm-check docs docker-build docker-up docker-up-mssql docker-down docker-logs docker-shell docker-restart docker-clean db-reset db-shell-pg db-shell-mysql db-shell-mssql ssl-certs quickstart

# Load local secrets/credentials from .env when present (copy .env.example -> .env).
-include .env
export

# Default target
help:
	@echo "truejoin - Available Commands"
	@echo "============================="
	@echo ""
	@echo "Development:"
	@echo "  make install      - Install dev + llm + odbc extras (editable)"
	@echo "  make lock         - Regenerate the hashed lock files (requires uv)"
	@echo "  make dev          - Run development server"
	@echo "  make test         - Run the unit test suite"
	@echo "  make test-integration - Run DB integration tests (needs Docker)"
	@echo "  make it-up / it / it-down - The same for SQL Server and Oracle, in containers (docker/it)"
	@echo "  make lint         - Lint, format-check, type-check, import contracts"
	@echo "  make format       - Auto-fix lint + format code (ruff)"
	@echo ""
	@echo "Release:"
	@echo "  make image        - Build the image (online)"
	@echo "  make wheelhouse   - Download the locked wheels into docker/wheelhouse"
	@echo "  make image-offline - Build the image with no network, from the wheelhouse"
	@echo "  make smoke        - Build, start docker/smoke, run scripts/smoke.py, tear down"
	@echo "  make demo-up      - The sample setup at http://localhost:8000/ui (make demo-down stops it)"
	@echo "  make demo-check   - Start the sample setup, check that it answers, tear down"
	@echo "  make helm-check   - Lint the chart and compare its rendering with the snapshot"
	@echo "  make docs         - Build the documentation, strictly"
	@echo ""
	@echo "Docker (Development):"
	@echo "  make docker-build - Build Docker images"
	@echo "  make docker-up    - Start all services"
	@echo "  make docker-up-mssql - Also start SQL Server (profile mssql, needs MSSQL_PASS)"
	@echo "  make docker-down  - Stop all services"
	@echo "  make docker-logs  - View logs"
	@echo "  make docker-shell - Shell into API container"
	@echo ""
	@echo "Utilities:"
	@echo "  make clean        - Clean up generated files"
	@echo "  make ssl-certs    - Generate self-signed SSL certs"

# ===========================================
# Development
# ===========================================

install:
	uv sync --all-extras

lock:
	uv lock

dev:
	uv run truejoin serve

test:
	uv run --frozen pytest tests/ -v --cov=truejoin --cov-report=html

# Real PostgreSQL + MySQL via testcontainers (Docker must be running). SQL
# Server runs too when the Microsoft ODBC driver is installed and the Docker
# engine is x86-64 (CI); otherwise it is skipped with a reason.
test-integration:
	uv run --frozen pytest tests -m integration -v

# SQL Server and Oracle, with a runner image that has their ODBC drivers
# (docker/it/README.md). The first `it-up` pulls and builds several GB.
IT_COMPOSE = docker compose -f docker/it/docker-compose.yml

it-up:
	$(IT_COMPOSE) up -d --wait oracle mssql
	$(IT_COMPOSE) --profile run build runner

it:
	$(IT_COMPOSE) --profile run run --rm runner

it-down:
	$(IT_COMPOSE) --profile run down -v --remove-orphans

# ===========================================
# Release
# ===========================================

IMAGE ?= truejoin:dev
SMOKE_COMPOSE = docker compose -f docker/smoke/docker-compose.yml

image:
	docker build -t $(IMAGE) .

# The locked wheels for the image's platform, fetched once on a connected
# machine. Built inside the builder image so they match what it will install.
wheelhouse:
	rm -rf docker/wheelhouse
	docker build --target wheelhouse --output type=local,dest=docker/wheelhouse .

# No network at all: wheels from docker/wheelhouse, ODBC drivers vendored
# (docker/vendor) or left out. Base images must already be present locally.
image-offline:
	docker build --network none --build-arg DEPS=wheelhouse \
		--build-arg WITH_MSSQL_ODBC=$(or $(WITH_MSSQL_ODBC),0) -t $(IMAGE) .

# The built image against a real PostgreSQL, in production mode, read-only.
smoke:
	docker build --build-arg WITH_MSSQL_ODBC=0 -t truejoin:smoke .
	$(SMOKE_COMPOSE) down -v --remove-orphans
	$(SMOKE_COMPOSE) up -d --wait
	python3 scripts/smoke.py; status=$$?; \
		[ $$status -eq 0 ] || $(SMOKE_COMPOSE) logs api | tail -60; \
		$(SMOKE_COMPOSE) down -v --remove-orphans; exit $$status

# The sample setup (scripts/demo): a PostgreSQL with made-up data and the image
# built from this checkout, every console page on, for this machine alone.
DEMO_COMPOSE = docker compose -f scripts/demo/docker-compose.yml
DASHBOARD_COMPOSE = docker compose -f scripts/dashboard-demo/docker-compose.yml

demo-up:
	$(DEMO_COMPOSE) up --build -d --wait
	@echo "The console is at http://localhost:8000/ui (or DEMO_PORT); the sample keys are in scripts/demo/config.yaml."

demo-down:
	$(DEMO_COMPOSE) down

# What CI runs: the one command the README gives, then that the setup answers.
demo-check:
	$(DEMO_COMPOSE) down -v --remove-orphans
	$(DEMO_COMPOSE) up --build -d --wait || { $(DEMO_COMPOSE) logs | tail -80; exit 1; }
	python3 scripts/demo/check.py; status=$$?; \
		[ $$status -eq 0 ] || $(DEMO_COMPOSE) logs api | tail -60; \
		$(DEMO_COMPOSE) down -v --remove-orphans; exit $$status

dashboard-demo-up:
	$(DASHBOARD_COMPOSE) up --build -d --wait
	@echo "Superset is at http://localhost:8088 (admin / admin); the console at http://localhost:8000/ui#admin/dashboards (key in scripts/dashboard-demo/console.yaml). Or: make dashboard-demo"

dashboard-demo:
	$(DASHBOARD_COMPOSE) run --rm truejoin dashboard auto -d satis -o /app/data/satis.yaml
	$(DASHBOARD_COMPOSE) run --rm truejoin dashboard publish -d satis -f /app/data/satis.yaml --title "Satış (demo)"

# The console's way, end to end: find, certify, publish, compare Superset's totals
# with the database's, unpublish. Needs Docker and about 2 GB for Superset's image.
dashboard-demo-check:
	$(DASHBOARD_COMPOSE) down -v --remove-orphans
	$(DASHBOARD_COMPOSE) up --build -d --wait || { $(DASHBOARD_COMPOSE) logs | tail -80; exit 1; }
	python3 scripts/dashboard-demo/check.py; status=$$?; \
		[ $$status -eq 0 ] || $(DASHBOARD_COMPOSE) logs console | tail -60; \
		$(DASHBOARD_COMPOSE) down -v --remove-orphans; exit $$status

dashboard-demo-down:
	$(DASHBOARD_COMPOSE) down -v

helm-check:
	helm lint helm/truejoin
	helm template truejoin helm/truejoin | diff -u helm/snapshots/default.yaml -
	helm template truejoin helm/truejoin -f helm/snapshots/hardened.values.yaml | diff -u helm/snapshots/hardened.yaml -

docs:
	uv run --frozen mkdocs build --strict

lint:
	uv run --frozen ruff check truejoin tests bench demo scripts
	uv run --frozen ruff format --check truejoin tests bench demo scripts
	uv run --frozen mypy truejoin

format:
	uv run --frozen ruff check --fix truejoin tests bench demo scripts
	uv run --frozen ruff format truejoin tests bench demo scripts

# ===========================================
# Docker Development
# ===========================================

docker-build:
	docker-compose build

docker-up:
	docker-compose up -d
	@echo ""
	@echo "Services started!"
	@echo "  API:     http://localhost:8000"
	@echo "  Swagger: http://localhost:8000/docs"
	@echo "  Adminer: http://localhost:8080"
	@echo ""

docker-up-mssql:
	docker-compose --profile mssql up -d

docker-down:
	docker-compose --profile mssql down

docker-logs:
	docker-compose logs -f

docker-shell:
	docker-compose exec api /bin/bash

docker-restart:
	docker-compose restart api

docker-clean:
	docker-compose down -v --rmi local

# ===========================================
# Database
# ===========================================

db-reset:
	docker-compose down -v
	docker-compose up -d postgres mysql
	@echo "Waiting for databases to initialize..."
	@sleep 10
	docker-compose up -d api

db-shell-pg:
	docker-compose exec postgres psql -U postgres -d testdb

db-shell-mysql:
	docker-compose exec mysql mysql -u root -p"$(MYSQL_PASS)" $(MYSQL_DB)

db-shell-mssql:
	docker-compose exec mssql /opt/mssql-tools18/bin/sqlcmd -C -U sa -P "$(MSSQL_PASS)"

# ===========================================
# Utilities
# ===========================================

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "htmlcov" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name ".coverage" -delete 2>/dev/null || true

ssl-certs:
	@mkdir -p docker/nginx/ssl
	openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
		-keyout docker/nginx/ssl/key.pem \
		-out docker/nginx/ssl/cert.pem \
		-subj "/C=US/ST=State/L=City/O=Organization/CN=localhost"
	@echo "SSL certificates generated in docker/nginx/ssl/"

# ===========================================
# Quick Start
# ===========================================

quickstart: docker-build docker-up
	@echo ""
	@echo "Quick start complete! Try these commands:"
	@echo ""
	@echo "  # List all users"
	@echo "  curl http://localhost:8000/api/v1/users"
	@echo ""
	@echo "  # Get products with filtering"
	@echo "  curl 'http://localhost:8000/api/v1/products?filter[status]=active'"
	@echo ""
	@echo "  # Create a new user"
	@echo "  curl -X POST http://localhost:8000/api/v1/users \\"
	@echo "    -H 'Content-Type: application/json' \\"
	@echo "    -d '{\"username\":\"test\",\"email\":\"test@example.com\",\"password_hash\":\"hash\"}'"
	@echo ""
