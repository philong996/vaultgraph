"""Print the API's OpenAPI schema as JSON: `python -m vaultgraph.api.openapi`.

Needs no server and no Neo4j. `npm run gen:api` in web/ writes it to
web/openapi.json and generates the TypeScript types from it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from vaultgraph.api.app import create_app
from vaultgraph.config import Settings, VaultConfig


def schema() -> dict:
    # Only the routes and models matter; the vault path is never read.
    return create_app(Settings(vault=VaultConfig(path=Path(".")))).openapi()


def dumps() -> str:
    return json.dumps(schema(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    sys.stdout.write(dumps())
