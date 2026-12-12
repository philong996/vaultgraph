"""Apply `queries/schema.cypher`: constraints and indexes, all `IF NOT EXISTS`."""

from __future__ import annotations

from pathlib import Path

from vaultgraph.config import PROJECT_ROOT
from vaultgraph.graph.client import GraphClient

SCHEMA_FILE = PROJECT_ROOT / "queries" / "schema.cypher"


def statements(path: Path = SCHEMA_FILE) -> list[str]:
    """Statements separated by `;`, with `//` comment lines removed."""
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if not ln.strip().startswith("//")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def apply(client: GraphClient, path: Path = SCHEMA_FILE) -> int:
    stmts = statements(path)
    for s in stmts:
        client.run_cypher(s)
    return len(stmts)
