"""Turn sync entries into the rows the loader writes. Pure: no Neo4j.

See specs/01-graph-build/spec.md, Load.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from vaultgraph.models.domain import NOTE_CLASSES, NoteBase, NoteEntry, ParsedNote

LINKS_TO = "LINKS_TO"

# Every managed node property of all four entities, so a property the note
# no longer has is written as null and removed. `label` is stored as a label,
# `path` is the merge key.
NODE_PROPS: list[str] = sorted(
    {name for cls in NOTE_CLASSES.values() for name in cls.model_fields} - {"label", "path"}
)


def node_row(node: NoteBase) -> dict[str, Any]:
    data = node.model_dump()
    return {"path": node.path, "label": data["label"], "props": {k: data.get(k) for k in NODE_PROPS}}


def edge_rows(rec: ParsedNote) -> list[dict[str, Any]]:
    """One row per (source, type, target), in reading order: frontmatter first."""
    src = rec.node.path
    out: dict[tuple[str, str], dict[str, Any]] = {}

    def keep(item) -> bool:
        return item.resolution == "note" and item.resolved_path != src

    def link(dst: str, section: str) -> None:
        props = out.setdefault((LINKS_TO, dst), {"count": 0, "sections": []})
        props["count"] += 1
        if section not in props["sections"]:
            props["sections"].append(section)

    for f in rec.frontmatter_links:
        if keep(f):
            link(f.resolved_path, f"frontmatter: {f.field}")
            out.setdefault((f.rel, f.resolved_path), {})
    for lk in rec.links:
        if keep(lk):
            link(lk.resolved_path, lk.section)
    for t in rec.typed_relations:
        if keep(t):
            out.setdefault((t.type, t.resolved_path), {"evidence": t.evidence, "source": "user"})
    return [{"src": src, "type": typ, "dst": dst, "props": props} for (typ, dst), props in out.items()]


@dataclass
class LoadPlan:
    delete: list[str] = field(default_factory=list)  # removed notes
    nodes: list[dict[str, Any]] = field(default_factory=list)  # every entry with a parsed note
    rebuild: list[str] = field(default_factory=list)  # notes whose outgoing edges are rebuilt
    edges: list[dict[str, Any]] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.delete or self.nodes)


def plan(entries: list[NoteEntry]) -> LoadPlan:
    p = LoadPlan()
    for e in entries:
        if e.status == "removed":
            p.delete.append(e.path)
        elif e.note is not None:
            p.nodes.append(node_row(e.note.node))
            if e.rebuild:
                p.rebuild.append(e.path)
                p.edges.extend(edge_rows(e.note))
    return p
