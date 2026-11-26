"""Stats report: counts, consistency checks, and things worth a look, as `output/stats.md`.

Queries live in `queries/stats/`. A check passes when it returns no rows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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
LOOKS = {
    "look_duplicate_titles": "Duplicate titles",
}


@dataclass
class Stats:
    totals: dict[str, Any] = field(default_factory=dict)
    by_label: Rows = field(default_factory=list)
    by_subtype: Rows = field(default_factory=list)
    edges: Rows = field(default_factory=list)
    unresolved_distinct: int = 0
    unresolved_top: Rows = field(default_factory=list)
    checks: dict[str, Rows] = field(default_factory=dict)
    looks: dict[str, Rows] = field(default_factory=dict)


def edge_types(settings: Settings) -> list[str]:
    """Every allowed note-to-note edge type: LINKS_TO, the vocabulary, and the frontmatter edges."""
    frontmatter = {e.type for e in settings.relations.frontmatter_edges}
    vocabulary = {relation_type(v) for v in settings.relations.vocabulary}
    return sorted({LINKS_TO} | vocabulary | frontmatter)


def collect(client: GraphClient, settings: Settings, top: int = 20) -> Stats:
    allowed = edge_types(settings)

    def q(name: str, **params: Any) -> Rows:
        return client.run_named(f"stats/{name}", **params)

    s = Stats(
        totals=q("note_totals")[0],
        by_label=q("notes_by_label"),
        by_subtype=q("notes_by_subtype"),
        edges=q("edges_by_type"),
        unresolved_distinct=q("unresolved_distinct")[0]["targets"],
        unresolved_top=q("unresolved_top", limit=top),
    )
    params = {"check_unknown_edge_types": {"allowed": allowed}}
    s.checks = {name: q(name, **params.get(name, {})) for name in CHECKS}
    s.looks = {name: q(name, **params.get(name, {})) for name in LOOKS}
    return s


def _cell(v: Any) -> str:
    if isinstance(v, list):
        v = ", ".join(map(str, v))
    return str(v).replace("|", "\\|")


def _table(rows: Rows) -> list[str]:
    if not rows:
        return ["None."]
    cols = list(rows[0])
    out = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    out += ["| " + " | ".join(_cell(r[c]) for c in cols) + " |" for r in rows]
    return out


def render(s: Stats, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    edges_total = sum(r["edges"] for r in s.edges)
    passed = sum(not rows for rows in s.checks.values())
    out = [
        "# Graph stats",
        "",
        f"Generated {now:%Y-%m-%d %H:%M} UTC.",
        "",
        f"- Notes: {s.totals['notes']} ({s.totals['empty_notes']} empty)",
        f"- Edges: {edges_total}",
        f"- Distinct unresolved targets: {s.unresolved_distinct}",
        f"- Checks: {passed} of {len(s.checks)} empty",
        "",
        "## Notes by label",
        "",
        *_table(s.by_label),
        "",
        "## Notes by label and subtype",
        "",
        *_table(s.by_subtype),
        "",
        "## Edges by type",
        "",
        "`link_count` is the sum of `count` (only `LINKS_TO` has it).",
        "",
        *_table(s.edges),
        "",
        f"## Most-wanted notes (top {len(s.unresolved_top)})",
        "",
        *_table(s.unresolved_top),
        "",
        "## Checks",
        "",
        "Each should be empty.",
    ]
    for name, title in CHECKS.items():
        rows = s.checks[name]
        out += ["", f"### {'PASS' if not rows else 'FAIL'}: {title}", "", *_table(rows)]
    out += ["", "## Worth a look", "", "Not errors, but worth reading."]
    for name, title in LOOKS.items():
        rows = s.looks[name]
        out += ["", f"### {title} ({len(rows)})", "", *_table(rows)]
    return "\n".join(out) + "\n"


def write(s: Stats, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(s), encoding="utf-8")
    return path
