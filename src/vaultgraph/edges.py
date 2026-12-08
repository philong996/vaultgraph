"""Every note-to-note edge, for the Edges page (specs/05-page-for-edges/spec.md).

`edge_list()` returns one row per stored edge with its two notes. What wrote an
edge (`kind`) and where in the note (`origin`) depend on the config's frontmatter
edges, so they are worked out here, by pure functions, instead of in the query.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from vaultgraph.config import Settings
from vaultgraph.graph.client import GraphClient
from vaultgraph.graph.rows import LINKS_TO
from vaultgraph.text import relation_type

Kind = Literal["link", "relation", "frontmatter"]
Origin = Literal["body", "frontmatter", "both"]

# A LINKS_TO section written for a link in a frontmatter field: "frontmatter: author".
FRONTMATTER_SECTION = "frontmatter: "


class EdgeRow(BaseModel):
    source: str
    source_label: str | None = None
    source_subtype: str | None = None
    type: str
    target: str
    target_label: str | None = None
    target_subtype: str | None = None
    kind: Kind
    origin: Origin
    field: str | None = None  # the frontmatter field, for frontmatter edges
    count: int | None = None  # LINKS_TO only: how many times the link is written
    sections: list[str] = []  # LINKS_TO only
    evidence: str | None = None  # typed relations only: the line it is written on
    typed_pair: bool | None = None  # LINKS_TO only: a typed edge joins the same notes, same direction


def frontmatter_fields(settings: Settings) -> dict[str, str]:
    """Frontmatter edge type -> its field, e.g. AUTHORED_BY -> author (the first, if several)."""
    fields: dict[str, str] = {}
    for e in settings.relations.frontmatter_edges:
        fields.setdefault(e.type, e.field)
    return fields


def kind_of(edge_type: str, frontmatter_types: set[str] | dict[str, str]) -> Kind:
    if edge_type == LINKS_TO:
        return "link"
    return "frontmatter" if edge_type in frontmatter_types else "relation"


def origin_of(kind: Kind, sections: list[str]) -> Origin:
    """Typed relations are written in the body, frontmatter edges in the frontmatter;
    a plain link in either or both, as its sections say."""
    if kind != "link":
        return "body" if kind == "relation" else "frontmatter"
    in_frontmatter = [s.startswith(FRONTMATTER_SECTION) for s in sections]
    if in_frontmatter and all(in_frontmatter):
        return "frontmatter"
    return "both" if any(in_frontmatter) else "body"


def to_row(r: dict[str, Any], fields: dict[str, str]) -> EdgeRow:
    kind = kind_of(r["type"], fields)
    return EdgeRow(
        **{k: r[k] for k in ("source", "source_label", "source_subtype", "type", "target", "target_label",
                             "target_subtype", "count", "sections", "evidence", "typed_pair")},
        kind=kind,
        origin=origin_of(kind, r["sections"] or []),
        field=fields.get(r["type"]) if kind == "frontmatter" else None,
    )


def edge_list(
    client: GraphClient, settings: Settings, note: str | None = None, type: str | None = None, kind: Kind | None = None,
) -> list[EdgeRow]:
    """Every note-to-note edge, by type, source, and target (about 1700 rows). With filters, only
    the edges from or to `note`, of `type` (BELONG_TO, or as written: belong-to), or of `kind`."""
    fields = frontmatter_fields(settings)
    rows = [to_row(r, fields) for r in client.run_named("edges/list")]
    t = relation_type(type) if type else None
    return [
        e for e in rows
        if (note is None or note in (e.source, e.target)) and (t is None or e.type == t) and (kind is None or e.kind == kind)
    ]
