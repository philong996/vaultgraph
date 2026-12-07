# Thin wrappers around the vaultgraph CLI, pytest, and docker compose.
# Run `make` to list the commands.
#
# VAULT=<path>  vault to read (default: VAULTGRAPH_VAULT_PATH in .env)
# NOTE=<path>   note to parse, absolute or relative to the vault
# Q=<text>      query for search

.DEFAULT_GOAL := help

# Command-line variables reach the recipes as environment variables, so paths with spaces are safe.
export VAULT NOTE Q

CLI = uv run vaultgraph $(if $(VAULT),--vault "$$VAULT")

.PHONY: help setup config up down logs schema parse sync sync-full sync-dry-run sync-offline graph-health knowledge embed pipeline search serve-api serve-web test test-integration test-model golden

help: ## List the commands
	@awk -F ':.*## ' '/^[a-z-]+:.*## / {printf "  %-17s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo
	@echo '  Optional: VAULT=<path> for config, parse, sync, graph-health, knowledge, embed, pipeline, search, and serve-api'
	@echo '  After a model change: uv run vaultgraph embed --rebuild'

setup: .env ## Install Python deps (with embeddings and GDS) and create .env if missing
	uv sync --extra embed --extra analytics

# No prerequisites, so an existing .env is never overwritten.
.env:
	cp .env.example .env
	@echo 'Created .env: set NEO4J_PASSWORD and VAULTGRAPH_VAULT_PATH'

config: ## Print the effective settings
	$(CLI) config

up: ## Start Neo4j
	docker compose up -d

down: ## Stop Neo4j (data is kept)
	docker compose down

logs: ## Follow the Neo4j logs
	docker compose logs -f

schema: ## Apply Neo4j constraints and indexes
	$(CLI) schema

parse: ## Print one parsed note: make parse NOTE="Evergreen/<Note>.md"
	$(if $(NOTE),,$(error usage: make parse NOTE="Evergreen/<Note>.md"))
	$(CLI) parse "$$NOTE"

sync: ## Sync the vault into Neo4j (change detection)
	$(CLI) sync

sync-full: ## Sync, re-parsing and rebuilding every note
	$(CLI) sync --full

sync-dry-run: ## Show what sync would do, without writing to Neo4j
	$(CLI) sync --dry-run

sync-offline: ## Parse without Neo4j, every note treated as new
	$(CLI) sync --offline

graph-health: ## Write output/graph-health.md: graph counts and checks
	$(CLI) graph-health

knowledge: ## Write output/knowledge.md: knowledge features
	$(CLI) knowledge

embed: ## Chunk and embed the notes changed since the last embed (run sync first)
	$(CLI) embed

pipeline: ## Full flow: sync, then embed the changed notes
	$(CLI) pipeline

search: ## Find the notes nearest to a query: make search Q="tham ái là gì"
	$(if $(Q),,$(error usage: make search Q="<query>"))
	$(CLI) search "$$Q"

# --reload restarts the API when a .py file under src/vaultgraph changes. Queries
# (queries/*.cypher) are read on every request, so they need no restart.
serve-api: ## Run the backend API on http://127.0.0.1:8765 (docs at /docs); restarts on code changes
	$(CLI) serve --reload

serve-web: web/node_modules ## Run the web app on http://127.0.0.1:5173 (run serve-api in another terminal)
	cd web && npm run dev

# Installs the web app's packages the first time, and again when package.json changes.
web/node_modules: web/package.json web/package-lock.json
	cd web && npm install
	@touch web/node_modules

test: ## Run the unit tests
	uv run pytest

test-integration: ## Run the integration tests (needs Docker; uses a throwaway Neo4j)
	uv run pytest -m integration

test-model: ## Run the smoke tests with the real embedding model in resources/
	uv run pytest -m model

golden: ## Rewrite the golden snapshots, then review the diff
	UPDATE_GOLDEN=1 uv run pytest tests/unit/test_golden.py
