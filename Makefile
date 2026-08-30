# ─────────────────────────────────────────────────────────────
# Dihadi Backend — developer workflow
# ─────────────────────────────────────────────────────────────
.DEFAULT_GOAL := help
SHELL := /bin/bash

RUN        := uv run
APP        := backend.main:app
SRC        := src
HOST       ?= 127.0.0.1
PORT       ?= 8000
COMPOSE    := docker compose -f docker-compose.dev.yml

# ---- meta ---------------------------------------------------------------------
.PHONY: help
help:  ## Show this help
	@grep -hE '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'

# ---- environment -----------------------------------------------------------------
.PHONY: install
install:  ## Sync all dependencies (incl. dev) into the venv
	uv sync --all-extras --dev

.PHONY: lock
lock:  ## Re-resolve and update uv.lock
	uv lock

.PHONY: env
env:  ## Create .env from .env.example if missing
	@test -f .env || (cp .env.example .env && echo "created .env")

# ---- run -----------------------------------------------------------------------
.PHONY: dev
dev: env  ## Run the API with autoreload
	$(RUN) uvicorn $(APP) --reload --host $(HOST) --port $(PORT) --no-access-log

.PHONY: run
run: env  ## Run the API without autoreload (prod-like)
	$(RUN) uvicorn $(APP) --host $(HOST) --port $(PORT) --no-access-log

.PHONY: shell
shell:  ## Open a Python REPL with the app importable
	$(RUN) python

# ---- quality -----------------------------------------------------------------
.PHONY: lint
lint:  ## Ruff lint
	$(RUN) ruff check .

.PHONY: format
format:  ## Ruff format + import sort (writes changes)
	$(RUN) ruff format .
	$(RUN) ruff check --select I --fix .

.PHONY: format-check
format-check:  ## Verify formatting without writing
	$(RUN) ruff format --check .

.PHONY: typecheck
typecheck:  ## mypy over the source tree
	$(RUN) mypy $(SRC)/backend

.PHONY: check
check: lint format-check typecheck test  ## Run everything CI runs

.PHONY: precommit
precommit:  ## Run pre-commit on all files
	$(RUN) pre-commit run --all-files

# ---- tests -------------------------------------------------------------------
.PHONY: test
test:  ## Run the test suite
	$(RUN) pytest

.PHONY: test-cov
test-cov:  ## Run tests with coverage report
	$(RUN) pytest --cov=$(SRC)/backend --cov-report=term-missing

.PHONY: test-watch
test-watch:  ## Re-run tests on file changes
	$(RUN) pytest-watch

# ---- database / migrations -------------------------------------------------------
# Usage: make migration m="add users table"
.PHONY: migration
migration:  ## Autogenerate a migration  (m="message")
	@test -n "$(m)" || (echo 'set m="<message>"'; exit 1)
	$(RUN) alembic revision --autogenerate -m "$(m)"

.PHONY: migration-empty
migration-empty:  ## Create an empty migration  (m="message")
	@test -n "$(m)" || (echo 'set m="<message>"'; exit 1)
	$(RUN) alembic revision -m "$(m)"

.PHONY: migrate
migrate:  ## Apply all pending migrations
	$(RUN) alembic upgrade head

# ---- drizzle-kit-style aliases -------------------------------------------------
.PHONY: db-generate
db-generate:  ## drizzle-kit generate — autogenerate a migration  (optional m="message")
	$(RUN) alembic revision --autogenerate $(if $(m),-m "$(m)")

.PHONY: db-migrate
db-migrate:  ## drizzle-kit migrate — apply all pending migrations
	$(RUN) alembic upgrade head

.PHONY: db-push
db-push:  ## drizzle-kit push — autogenerate and apply in one step (DEV ONLY)
	$(RUN) alembic revision --autogenerate $(if $(m),-m "$(m)")
	$(RUN) alembic upgrade head

.PHONY: downgrade
downgrade:  ## Roll back one migration
	$(RUN) alembic downgrade -1

.PHONY: db-current
db-current:  ## Show the current DB revision
	$(RUN) alembic current

.PHONY: db-history
db-history:  ## Show migration history
	$(RUN) alembic history --indicate-current

.PHONY: db-heads
db-heads:  ## Show head revision(s) — should be exactly one
	$(RUN) alembic heads

.PHONY: db-reset
db-reset:  ## Drop everything and re-apply from zero (DEV ONLY)
	$(RUN) alembic downgrade base
	$(RUN) alembic upgrade head

# ---- docker ----------------------------------------------------------------------
.PHONY: up
up:  ## Start the docker dev stack
	$(COMPOSE) up -d

.PHONY: down
down:  ## Stop the docker dev stack
	$(COMPOSE) down

.PHONY: logs
logs:  ## Tail docker stack logs
	$(COMPOSE) logs -f --tail=100

.PHONY: ps
ps:  ## Show docker stack status
	$(COMPOSE) ps

.PHONY: build
build:  ## Rebuild docker images
	$(COMPOSE) build

# ---- housekeeping --------------------------------------------------------------
.PHONY: clean
clean:  ## Remove caches and build artifacts
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf .mypy_cache .ruff_cache .pytest_cache .coverage htmlcov dist build
