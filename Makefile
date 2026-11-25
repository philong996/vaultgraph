# Thin wrappers around the vaultgraph CLI, pytest, and docker compose.
# Run `make` to list the commands.
#
# VAULT=<path>  vault to read (default: VAULTGRAPH_VAULT_PATH in .env)
# NOTE=<path>   note to parse, absolute or relative to the vault

.DEFAULT_GOAL := help

# Command-line variables reach the recipes as environment variables, so paths with spaces are safe.
export VAULT NOTE

CLI = uv run vaultgraph $(if $(VAULT),--vault "$$VAULT")

.PHONY: help setup config up down logs parse sync sync-full sync-offline test golden

help: ## List the commands
	@awk -F ':.*## ' '/^[a-z-]+:.*## / {printf "  %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo
	@echo '  Optional: VAULT=<path> for config, parse, and sync commands'

setup: .env ## Install Python deps and create .env if missing
	uv sync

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

parse: ## Print one parsed note: make parse NOTE="Evergreen/<Note>.md"
	$(if $(NOTE),,$(error usage: make parse NOTE="Evergreen/<Note>.md"))
	$(CLI) parse "$$NOTE"

sync: ## Sync with change detection against Neo4j
	$(CLI) sync

sync-full: ## Sync, re-parsing every note
	$(CLI) sync --full

sync-offline: ## Sync without Neo4j, every note treated as new
	$(CLI) sync --offline

test: ## Run the tests
	uv run pytest

golden: ## Rewrite the golden snapshots, then review the diff
	UPDATE_GOLDEN=1 uv run pytest tests/unit/test_golden.py
