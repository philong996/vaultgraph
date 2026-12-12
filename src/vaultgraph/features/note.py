"""One note: its properties and edges for the note page, its edges alone for the MCP
server, and every note's row for the notes list.

`note()` returns a note's properties and edges, `note_edges()` its edges without the
properties, `note_list()` every note with the facts the notes list filters on. The
edge grouping is pure, so it can be tested without Neo4j.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from vaultgraph.features.common import EdgeNote, Rows, edge_note, native
from vaultgraph.graph.client import GraphClient
from vaultgraph.models.domain import LINKS_TO

# :Note properties that are internal bookkeeping, not shown on the note page.
HIDDEN = {"body_hash", "title_key", "chunked_hash", "chunked_with", "synced_at"}
# Properties every note has; the rest are entity-specific and go to `properties`.
SHARED = {"path", "title", "subtype", "aliases", "tags", "word_count", "is_empty", "mtime", "unresolved_targets"}


def entity_properties(props: dict[str, Any]) -> dict[str, Any]:
    """The entity-specific properties a note actually has, by name. Every note of an entity
    stores all of its properties, so one that doesn't apply (an event's `years` on a person) is
    null or an empty list; both are left out."""
    return {k: v for k, v in sorted(props.items()) if k not in SHARED and v is not None and v != []}


class EdgeGroup(BaseModel):
    type: str
    notes: list[EdgeNote]


class NoteDetail(BaseModel):
    path: str
    title: str
    label: str | None = None
    subtype: str | None = None
    aliases: list[str] = []
    tags: list[str] = []
    word_count: int = 0
    is_empty: bool = False
    mtime: datetime | None = None
    unresolved_targets: list[str] = []
    properties: dict[str, Any] = {}
    out_edges: list[EdgeGroup] = []
    in_edges: list[EdgeGroup] = []
    chunks: int = 0


class NoteEdges(BaseModel):
    """A note's edges, without the properties, aliases, and tags its frontmatter already shows."""

    path: str
    title: str
    label: str | None = None
    subtype: str | None = None
    out_edges: list[EdgeGroup] = []
    in_edges: list[EdgeGroup] = []
    unresolved_targets: list[str] = []  # links to notes that don't exist
    chunks: int = 0


class NoteRow(BaseModel):
    """One row of the notes list: what a note is and how connected it is."""

    path: str
    title: str
    label: str | None = None
    subtype: str | None = None
    tags: list[str] = []
    words: int = 0
    empty: bool = False
    mtime: datetime | None = None
    links_in: int = 0  # distinct notes with an edge to this one
    links_out: int = 0  # distinct notes this one has an edge to
    typed: int = 0  # edges other than LINKS_TO, either direction
    unresolved: int = 0  # links to notes that do not exist
    chunks: int = 0


def group_edges(rows: Rows) -> list[EdgeGroup]:
    """Edge rows `{type, path, title, label, count}` grouped by type.

    Typed relations and frontmatter edges first, alphabetically; LINKS_TO last,
    since every typed relation also has a LINKS_TO and the typed one says more.
    """
    by_type: dict[str, list[EdgeNote]] = defaultdict(list)
    for r in rows:
        by_type[r["type"]].append(edge_note(r))
    order = sorted(by_type, key=lambda t: (t == LINKS_TO, t))
    return [EdgeGroup(type=t, notes=sorted(by_type[t], key=lambda n: n.path)) for t in order]


def note_row(client: GraphClient, path: str) -> dict[str, Any] | None:
    """The `note/note` row: the note's properties, label, edges out and in, and chunk count."""
    rows = client.run_named("note/note", path=path)
    return rows[0] if rows else None


def note(client: GraphClient, path: str) -> NoteDetail | None:
    row = note_row(client, path)
    if row is None:
        return None
    props = {k: native(v) for k, v in row["props"].items() if k not in HIDDEN}
    return NoteDetail(
        **{k: v for k, v in props.items() if k in SHARED and v is not None},
        label=row["label"],
        properties=entity_properties(props),
        out_edges=group_edges(row["out_edges"]),
        in_edges=group_edges(row["in_edges"]),
        chunks=row["chunks"],
    )


def note_edges(client: GraphClient, path: str) -> NoteEdges | None:
    """A note's edges in and out by type, its unresolved links, and its chunk count."""
    found = note(client, path)
    if found is None:
        return None
    return NoteEdges(**found.model_dump(include=set(NoteEdges.model_fields)))


def note_list(client: GraphClient) -> list[NoteRow]:
    """Every note, by path. Returned whole (about 1200 rows): the app filters and sorts."""
    return [NoteRow(**{k: native(v) for k, v in r.items()}) for r in client.run_named("note/list")]
