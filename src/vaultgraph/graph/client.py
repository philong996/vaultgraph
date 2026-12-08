"""Neo4j driver and named-query runner. The only module that talks to Neo4j."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from neo4j import READ_ACCESS, WRITE_ACCESS, Driver, GraphDatabase, ManagedTransaction, NotificationMinimumSeverity, RoutingControl

from vaultgraph.config import PROJECT_ROOT, Neo4jSettings
from vaultgraph.models.domain import StoredNote

QUERIES_DIR = PROJECT_ROOT / "queries"

T = TypeVar("T")


def load_query(name: str, base: Path = QUERIES_DIR) -> str:
    return (base / f"{name}.cypher").read_text(encoding="utf-8")


class ReadOnly(RuntimeError):
    """A write asked of a read-only client."""


class GraphClient:
    def __init__(self, settings: Neo4jSettings, read_only: bool = False, **driver_options: Any):
        """`driver_options` go to the driver, e.g. short timeouts for the API, which
        should answer "Neo4j is down" at once instead of retrying for 30 s.

        `read_only` runs every query in a read transaction, so Neo4j refuses a write in
        any of them, and `write()` raises: the API and the MCP server only read."""
        self.settings = settings
        self.read_only = read_only
        self._driver: Driver = GraphDatabase.driver(
            settings.uri,
            auth=(settings.user, settings.password),
            # Hints such as "relationship type DEPEND_ON does not exist" are expected
            # (a vocabulary type no note uses yet) and would only clutter the command output.
            notifications_min_severity=NotificationMinimumSeverity.OFF,
            **driver_options,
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
            load_query(name), params, database_=self.settings.database,
            routing_=RoutingControl.READ if self.read_only else RoutingControl.WRITE,
        )
        return [r.data() for r in records]

    def run_cypher(self, query: str, **params: Any) -> list[dict[str, Any]]:
        """One auto-commit statement, e.g. schema DDL, which can't share a transaction with data."""
        mode = READ_ACCESS if self.read_only else WRITE_ACCESS
        with self._driver.session(database=self.settings.database, default_access_mode=mode) as s:
            return [r.data() for r in s.run(query, params)]

    def write(self, work: Callable[[ManagedTransaction], T]) -> T:
        """Run `work` in one write transaction: all of it commits, or none of it."""
        if self.read_only:
            raise ReadOnly("this Neo4j client is read-only")
        with self._driver.session(database=self.settings.database) as s:
            return s.execute_write(work)

    def fetch_note_state(self) -> dict[str, StoredNote]:
        out: dict[str, StoredNote] = {}
        for row in self.run_named("sync/note_state"):
            mtime = row.get("mtime")
            if hasattr(mtime, "to_native"):
                mtime = mtime.to_native()
            row["mtime"] = mtime
            out[row["path"]] = StoredNote.model_validate(row)
        return out
