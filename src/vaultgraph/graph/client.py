"""Neo4j driver and named-query runner. The only module that talks to Neo4j.

Phase 1 needs just the sync state read; the loader and schema arrive in Phase 2.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from neo4j import Driver, GraphDatabase

from vaultgraph.config import PROJECT_ROOT, Neo4jSettings
from vaultgraph.models.domain import StoredNote

QUERIES_DIR = PROJECT_ROOT / "queries"


def load_query(name: str, base: Path = QUERIES_DIR) -> str:
    return (base / f"{name}.cypher").read_text(encoding="utf-8")


class GraphClient:
    def __init__(self, settings: Neo4jSettings):
        self.settings = settings
        self._driver: Driver = GraphDatabase.driver(
            settings.uri, auth=(settings.user, settings.password)
        )

    def close(self) -> None:
        self._driver.close()

    def __enter__(self) -> GraphClient:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def verify(self) -> None:
        self._driver.verify_connectivity()

    def run_named(self, name: str, **params: Any) -> list[dict[str, Any]]:
        records, _, _ = self._driver.execute_query(
            load_query(name), params, database_=self.settings.database
        )
        return [r.data() for r in records]

    def fetch_note_state(self) -> dict[str, StoredNote]:
        out: dict[str, StoredNote] = {}
        for row in self.run_named("note_state"):
            mtime = row.get("mtime")
            if hasattr(mtime, "to_native"):
                mtime = mtime.to_native()
            row["mtime"] = mtime
            out[row["path"]] = StoredNote.model_validate(row)
        return out
