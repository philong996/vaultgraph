"""Graph health report: counts, checks, and duplicate titles, as `output/graph-health.md`.

Queries live in `queries/graph_health/`; a check passes when it returns no rows. The
knowledge features are a separate report, in `reports/knowledge.py`. The
results are only written to the file. See specs/02-stat-report/spec.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vaultgraph.config import Settings
from vaultgraph.graph.client import GraphClient
from vaultgraph.graph.rows import LINKS_TO
from vaultgraph.reports import markdown as md
from vaultgraph.text import relation_type

Rows = list[dict[str, Any]]

CHECKS = {
    "check_entity_labels": "Notes without exactly one entity label",
    "check_missing_links_to": "Typed relations or frontmatter edges without a matching LINKS_TO",
    "check_self_loops": "Self-loops",
    "check_unknown_edge_types": "Edge types outside LINKS_TO, the vocabulary, and the frontmatter edges",
}


@dataclass
class GraphHealth:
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


def edge_types(settings: Settings) -> list[str]:
    """Every allowed note-to-note edge type: LINKS_TO, the vocabulary, and the frontmatter edges."""
    frontmatter = {e.type for e in settings.relations.frontmatter_edges}
    vocabulary = {relation_type(v) for v in settings.relations.vocabulary}
    return sorted({LINKS_TO} | vocabulary | frontmatter)


def last_synced(client: GraphClient) -> datetime | None:
    """The newest `synced_at` in the graph, or None before the first sync."""
    last = client.run_named("graph_health/last_synced")[0]["last_synced_at"]
    return last.to_native() if hasattr(last, "to_native") else last


def collect(client: GraphClient, settings: Settings) -> GraphHealth:
    def q(name: str, **params: Any) -> Rows:
        return client.run_named(f"graph_health/{name}", **params)

    s = GraphHealth(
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


# --- Markdown ------------------------------------------------------------------


def render(s: GraphHealth, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    edges_total = sum(r["edges"] for r in s.edges)
    passed = sum(not rows for rows in s.checks.values())

    out = [
        *md.header("Graph health", s.vault, s.last_synced_at, now),
        "",
        "## Summary",
        "",
        f"- Notes: {s.totals.get('notes', 0)} ({s.totals.get('empty_notes', 0)} empty)",
        f"- Edges: {edges_total}",
        f"- Distinct unresolved targets: {s.unresolved_distinct}",
        f"- Checks: {passed} of {len(s.checks)} passed",
        f"- Duplicate titles: {len(s.duplicate_titles)}",
        "",
        "## Notes by label",
        "",
        *md.table(s.by_label),
        "",
        "## Notes by label and subtype",
        "",
        *md.table(s.by_subtype),
        "",
        "## Edges by type",
        "",
        "`link_count` is the sum of `count` (only `LINKS_TO` has it).",
        "",
        *md.table(s.edges),
        "",
        "## Checks",
        "",
        "Each should be empty.",
    ]
    for check, title in CHECKS.items():
        rows = s.checks.get(check, [])
        out += ["", f"### {'PASS' if not rows else 'FAIL'}: {title}", "", *md.table(rows)]
    out += ["", f"## Duplicate titles ({len(s.duplicate_titles)})", "", *md.table(s.duplicate_titles, full_paths=True)]
    return "\n".join(out) + "\n"


def write(s: GraphHealth, path: Path) -> Path:
    return md.write(render(s), path)
