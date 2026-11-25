#!/usr/bin/env bash
# Parse a vault and write output/notes.jsonl, running the CLI straight from this repo's source.
# `uv run` uses the project environment (installed in editable mode), so the latest code always runs;
# no separately installed `vaultgraph` tool is needed.
# Offline: Neo4j is not read, so every note is parsed as new. Nothing is written to the vault.
#
# Usage: scripts/generate-output.sh <vault>
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 <vault>" >&2
  exit 1
fi

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
uv run --project "$root" python -m vaultgraph.cli --vault "$1" sync --offline
