"""Graph health: counts, checks, and duplicate titles, shown by the API, the web app,
and the MCP server's `overview`.

Queries live in `queries/graph_health/`; a check passes when it returns no rows. The
knowledge features are in `reports/knowledge.py`. `collect()` gathers the rows;
`report()` is the typed record the interfaces return.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from vaultgraph.config import Settings
from vaultgraph.graph.client import GraphClient
from vaultgraph.graph.rows import LINKS_TO
from vaultgraph.text import relation_type

Rows = list[dict[str, Any]]

CHECKS = {
    "check_entity_labels": "Notes without exactly one entity label",
    "check_missing_links_to": "Typed relations or frontmatter edges without a matching LINKS_TO",
    "check_self_loops": "Self-loops",
    "check_unknown_edge_types": "Edge types outside LINKS_TO, the vocabulary, and the frontmatter edges",
}


@dataclass
class Collected:
    vault: Path | None = None
    last_synced_at: datetime | None = None
    totals: dict[str, Any] = field(default_factory=dict)
    by_label: Rows = field(default_factory=list)
    by_subtype: Rows = field(default_factory=list)
    edges: Rows = field(default_factory=list)
    unresolved_distinct: int = 0
    checks: dict[str, Rows] = field(default_factory=dict)
    duplicate_titles: Rows = field(default_factory=list)

    @property
    def failed_checks(self) -> dict[str, int]:
        """Check title -> failing rows, for the checks that failed."""
        return {CHECKS[name]: len(rows) for name, rows in self.checks.items() if rows}


class LabelCount(BaseModel):
    label: str
    notes: int


class SubtypeCount(BaseModel):
    label: str
    subtype: str
    notes: int


class EdgeCount(BaseModel):
    type: str
    edges: int
    link_count: int


class Check(BaseModel):
    name: str
    title: str
    passed: bool
    rows: list[dict[str, Any]]  # each check has its own columns


class DuplicateTitle(BaseModel):
    title_key: str
    paths: list[str]


class GraphHealth(BaseModel):
    last_synced_at: datetime | None
    notes: int
    empty_notes: int
    edges: int
    unresolved_targets: int
    by_label: list[LabelCount]
    by_subtype: list[SubtypeCount]
    edges_by_type: list[EdgeCount]
    checks: list[Check]
    duplicate_titles: list[DuplicateTitle]


def edge_types(settings: Settings) -> list[str]:
    """Every allowed note-to-note edge type: LINKS_TO, the vocabulary, and the frontmatter edges."""
    frontmatter = {e.type for e in settings.relations.frontmatter_edges}
    vocabulary = {relation_type(v) for v in settings.relations.vocabulary}
    return sorted({LINKS_TO} | vocabulary | frontmatter)


def last_synced(client: GraphClient) -> datetime | None:
    """The newest `synced_at` in the graph, or None before the first sync."""
    last = client.run_named("graph_health/last_synced")[0]["last_synced_at"]
    return last.to_native() if hasattr(last, "to_native") else last


def collect(client: GraphClient, settings: Settings) -> Collected:
    def q(name: str, **params: Any) -> Rows:
        return client.run_named(f"graph_health/{name}", **params)

    s = Collected(
        vault=settings.vault.path,
        last_synced_at=last_synced(client),
        totals=q("note_totals")[0],
        by_label=q("notes_by_label"),
        by_subtype=q("notes_by_subtype"),
        edges=q("edges_by_type"),
        unresolved_distinct=q("unresolved_distinct")[0]["targets"],
        duplicate_titles=q("look_duplicate_titles"),
    )
    params = {"check_unknown_edge_types": {"allowed": edge_types(settings)}}
    s.checks = {name: q(name, **params.get(name, {})) for name in CHECKS}
    return s



def report(client: GraphClient, settings: Settings) -> GraphHealth:
    """Graph health as one record: the totals, the counts by type, and every check with its rows."""
    h = collect(client, settings)
    return GraphHealth(
        last_synced_at=h.last_synced_at,
        notes=h.totals.get("notes", 0),
        empty_notes=h.totals.get("empty_notes", 0),
        edges=sum(r["edges"] for r in h.edges),
        unresolved_targets=h.unresolved_distinct,
        by_label=h.by_label,
        by_subtype=h.by_subtype,
        edges_by_type=h.edges,
        checks=[
            Check(name=name, title=title, passed=not h.checks.get(name), rows=h.checks.get(name, []))
            for name, title in CHECKS.items()
        ],
        duplicate_titles=h.duplicate_titles,
    )
