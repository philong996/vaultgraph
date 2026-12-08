"""One note and its surroundings: feature functions for the note page and the go-to-note box.

`note()` returns a note's properties and edges, `neighbourhood()` the notes and
edges within one or two hops for the graph view, `find_notes()` notes by title,
`note_list()` every note with the facts the notes list filters on.
The breadth-first expansion and the edge grouping are pure, so they can be
tested without Neo4j. See specs/04-web-ui/spec.md, New feature functions.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from vaultgraph.graph.client import GraphClient
from vaultgraph.graph.rows import LINKS_TO
from vaultgraph.text import plain, words

Rows = list[dict[str, Any]]

# :Note properties that are internal bookkeeping, not shown on the note page.
HIDDEN = {"body_hash", "title_key", "chunked_hash", "synced_at"}
# Properties every note has; the rest are entity-specific and go to `properties`.
SHARED = {"path", "title", "subtype", "aliases", "tags", "word_count", "is_empty", "mtime", "unresolved_targets"}


def entity_properties(props: dict[str, Any]) -> dict[str, Any]:
    """The entity-specific properties a note actually has, by name. Every note of an entity
    stores all of its properties, so one that doesn't apply (an event's `years` on a person) is
    null or an empty list; both are left out."""
    return {k: v for k, v in sorted(props.items()) if k not in SHARED and v is not None and v != []}


class NoteRef(BaseModel):
    path: str
    title: str
    label: str | None = None
    subtype: str | None = None


class EdgeNote(BaseModel):
    path: str
    title: str
    label: str | None = None
    count: int | None = None  # LINKS_TO only: how many times the link is written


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


class GraphNode(NoteRef):
    ring: int  # 0 for the center, then 1 or 2


class GraphEdge(BaseModel):
    source: str
    type: str
    target: str


class Neighbourhood(BaseModel):
    center: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    truncated: bool = False


# --- Pure helpers ----------------------------------------------------------------


def native(v: Any) -> Any:
    """Neo4j temporal values to Python ones; everything else unchanged."""
    return v.to_native() if hasattr(v, "to_native") else v


def group_edges(rows: Rows) -> list[EdgeGroup]:
    """Edge rows `{type, path, title, label, count}` grouped by type.

    Typed relations and frontmatter edges first, alphabetically; LINKS_TO last,
    since every typed relation also has a LINKS_TO and the typed one says more.
    """
    by_type: dict[str, list[EdgeNote]] = defaultdict(list)
    for r in rows:
        by_type[r["type"]].append(EdgeNote(path=r["path"], title=r["title"], label=r.get("label"),
                                           count=r.get("count") if r["type"] == LINKS_TO else None))
    order = sorted(by_type, key=lambda t: (t == LINKS_TO, t))
    return [EdgeGroup(type=t, notes=sorted(by_type[t], key=lambda n: n.path)) for t in order]


def expand(center: str, hops: int, limit: int, fetch: Callable[[list[str]], Rows]) -> tuple[dict[str, int], dict[str, NoteRef], bool]:
    """Breadth-first rings around `center`, at most `limit` notes in all.

    `fetch(paths)` returns the edges from or to those notes, one row per edge with
    the note on the other end (`other`, `title`, `label`, `subtype`). When the next
    ring doesn't fit, it keeps the notes with the most edges into the notes already
    in, and the expansion stops there. Returns path -> ring, the refs of the new
    notes, and whether a ring was cut.
    """
    ring = {center: 0}
    refs: dict[str, NoteRef] = {}
    frontier = [center]
    for depth in range(1, hops + 1):
        score: Counter[str] = Counter()
        for r in fetch(frontier):
            other = r["other"]
            if other in ring:
                continue
            score[other] += 1
            refs.setdefault(other, NoteRef(path=other, title=r["title"], label=r.get("label"), subtype=r.get("subtype")))
        if not score:
            break
        nxt = sorted(score, key=lambda p: (-score[p], p))
        room = max(limit - len(ring), 0)
        cut = len(nxt) > room
        for p in nxt[:room]:
            ring[p] = depth
        if cut:
            return ring, {p: refs[p] for p in ring if p in refs}, True
        frontier = nxt
    return ring, {p: refs[p] for p in ring if p in refs}, False


# --- Feature functions -------------------------------------------------------------


def note(client: GraphClient, path: str) -> NoteDetail | None:
    rows = client.run_named("notes/note", path=path)
    if not rows:
        return None
    row = rows[0]
    props = {k: native(v) for k, v in row["props"].items() if k not in HIDDEN}
    return NoteDetail(
        **{k: v for k, v in props.items() if k in SHARED and v is not None},
        label=row["label"],
        properties=entity_properties(props),
        out_edges=group_edges(row["out_edges"]),
        in_edges=group_edges(row["in_edges"]),
        chunks=row["chunks"],
    )


def neighbourhood(client: GraphClient, path: str, hops: int = 1, limit: int = 150) -> Neighbourhood | None:
    found = client.run_named("notes/refs", paths=[path])
    if not found:
        return None
    center = NoteRef(**found[0])
    ring, refs, truncated = expand(path, hops, limit, lambda ps: client.run_named("notes/neighbours", paths=ps))
    refs[path] = center
    nodes = [GraphNode(**refs[p].model_dump(), ring=r) for p, r in sorted(ring.items(), key=lambda kv: (kv[1], kv[0]))]
    edges = [GraphEdge(**e) for e in client.run_named("notes/edges_between", paths=list(ring))]
    return Neighbourhood(center=path, nodes=nodes, edges=edges, truncated=truncated)


def find_rank(query: str, title: str, aliases: list[str]) -> int | None:
    """How well a title (or an alias) matches the query, lower is better; None when it does not.

    Every word of the query must appear in the same title or alias, in any order,
    with or without accents. 0: it starts with the whole query; 1: every word
    starts a word of it; 2: the words appear inside words.
    """
    q, ws = plain(query), words(query)
    if not ws:
        return None
    best = None
    for name in [title, *aliases]:
        t = plain(name)
        if not all(w in t for w in ws):
            continue
        starts = set(t.split())
        rank = 0 if t.startswith(q) else 1 if all(any(s.startswith(w) for s in starts) for w in ws) else 2
        best = rank if best is None else min(best, rank)
    return best


def find_notes(client: GraphClient, query: str, limit: int = 20) -> list[NoteRef]:
    """Notes whose title or an alias holds every word of `query`, best match first, then
    the most linked-to. About 1200 titles are ranked in Python on each call."""
    if not words(query):
        return []
    ranked = []
    for r in client.run_named("notes/find"):
        rank = find_rank(query, r["title"], r["aliases"] or [])
        if rank is not None:
            ranked.append((rank, -r["in_links"], r["title"], r))
    ranked.sort(key=lambda x: x[:3])
    return [NoteRef(path=r["path"], title=r["title"], label=r["label"], subtype=r["subtype"]) for *_, r in ranked[:limit]]


def note_list(client: GraphClient) -> list[NoteRow]:
    """Every note, by path. Returned whole (about 1200 rows): the app filters and sorts."""
    return [NoteRow(**{k: native(v) for k, v in r.items()}) for r in client.run_named("notes/list")]
