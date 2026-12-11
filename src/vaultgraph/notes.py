"""One note and its surroundings: feature functions for the note page and the go-to-note box.

`note()` returns a note's properties and edges, `compass()` its relations placed
around it by `relations.compass`, `neighbourhood()` the notes and
edges within one or two hops for the graph view, `find_notes()` notes by title,
`note_list()` every note with the facts the notes list filters on.
`resolve_note()` turns what an agent calls a note (a path or a title) into the
note, and `note_edges()` is a note's edges without its properties, for the MCP server.
The breadth-first expansion, the edge grouping, the compass, and the matching are pure, so they
can be tested without Neo4j.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from vaultgraph.config import SIDES, CompassConfig, Settings, Side
from vaultgraph.graph.client import GraphClient
from vaultgraph.graph.rows import LINKS_TO
from vaultgraph.text import nfc, plain, relation_name, relation_type, words

Rows = list[dict[str, Any]]

# :Note properties that are internal bookkeeping, not shown on the note page.
HIDDEN = {"body_hash", "title_key", "chunked_hash", "chunked_with", "synced_at"}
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
    subtype: str | None = None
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


class CompassRow(BaseModel):
    relation: str  # as the vault writes it: belong-to
    # out: written in this note; in: written in the other note; both: a relation whose
    # name and inverse are the same (similar-to), whichever note wrote it
    direction: Literal["out", "in", "both"]
    label: str  # the relation's name (out, both) or inverse (in)
    notes: list[EdgeNote]


class CompassSide(BaseModel):
    side: Side
    name: str  # what the side means: "More general"
    rows: list[CompassRow]
    questions: list[str] = []  # the questions of the side's relations, only when it has no rows


class Compass(BaseModel):
    """A note's relations placed around it: north the more general ideas, south the more
    specific ones and what follows, west the alike, east the contrasts."""

    path: str
    title: str
    label: str | None = None
    subtype: str | None = None
    north: CompassSide
    south: CompassSide
    west: CompassSide
    east: CompassSide
    links_out: list[EdgeNote] = []  # plain links with no other edge between the two notes
    links_in: list[EdgeNote] = []
    other: list[CompassRow] = []  # frontmatter edges, and typed ones the compass doesn't place
    unresolved: list[str] = []  # links to notes that don't exist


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


def edge_note(r: dict[str, Any]) -> EdgeNote:
    return EdgeNote(path=r["path"], title=r["title"], label=r.get("label"), subtype=r.get("subtype"),
                    count=r.get("count") if r["type"] == LINKS_TO else None)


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


OPPOSITE: dict[str, str] = {"north": "south", "south": "north", "west": "west", "east": "east"}


def by_title(notes: list[EdgeNote]) -> list[EdgeNote]:
    return sorted(notes, key=lambda n: (plain(n.title), n.path))


def build_compass(head: dict[str, Any], out_rows: Rows, in_rows: Rows, unresolved: list[str],
                  cfg: CompassConfig | None) -> Compass:
    """Place a note's edges around it.

    `head` is the note's `path`, `title`, `label`, `subtype`; `out_rows` and `in_rows` its
    edges as `{type, path, title, label, subtype, count}`. A relation written in this note
    goes to its side under its name; written in the other note, under its inverse, on the
    opposite side for north and south. A relation whose name and inverse are the same
    is one row, each note once. A plain link is listed only when no other edge joins the
    two notes. A note's links to itself are left out.
    """
    me = head["path"]
    out_rows = [r for r in out_rows if r["path"] != me]
    in_rows = [r for r in in_rows if r["path"] != me]
    relations = cfg.relations if cfg else {}
    placed = {relation_type(k): k for k in relations}

    def notes_of(rows: Rows, edge_type: str) -> list[EdgeNote]:
        return [edge_note(r) for r in rows if r["type"] == edge_type]

    named: dict[str, list[CompassRow]] = {s: [] for s in SIDES}
    inverse: dict[str, list[CompassRow]] = {s: [] for s in SIDES}
    for key, rel in relations.items():
        t = relation_type(key)
        out, inn = notes_of(out_rows, t), notes_of(in_rows, t)
        if rel.name == rel.inverse and OPPOSITE[rel.side] == rel.side:
            seen = {n.path: n for n in [*out, *inn]}
            if seen:
                named[rel.side].append(CompassRow(relation=key, direction="both", label=rel.name, notes=by_title(list(seen.values()))))
            continue
        if out:
            named[rel.side].append(CompassRow(relation=key, direction="out", label=rel.name, notes=by_title(out)))
        if inn:
            inverse[OPPOSITE[rel.side]].append(CompassRow(relation=key, direction="in", label=rel.inverse, notes=by_title(inn)))

    def side(s: str) -> CompassSide:
        rows = named[s] + inverse[s]
        questions = [] if rows else [r.question for r in relations.values() if r.side == s]
        return CompassSide(side=s, name=cfg.sides[s] if cfg else s, rows=rows, questions=questions)  # type: ignore[arg-type]

    other: list[CompassRow] = []
    for direction, rows in (("out", out_rows), ("in", in_rows)):
        for t in sorted({r["type"] for r in rows} - set(placed) - {LINKS_TO}):
            other.append(CompassRow(relation=relation_name(t), direction=direction, label=relation_name(t),  # type: ignore[arg-type]
                                    notes=by_title(notes_of(rows, t))))

    joined = {r["path"] for r in [*out_rows, *in_rows] if r["type"] != LINKS_TO}
    return Compass(
        path=me, title=head["title"], label=head.get("label"), subtype=head.get("subtype"),
        north=side("north"), south=side("south"), west=side("west"), east=side("east"),
        links_out=by_title([n for n in notes_of(out_rows, LINKS_TO) if n.path not in joined]),
        links_in=by_title([n for n in notes_of(in_rows, LINKS_TO) if n.path not in joined]),
        other=other,
        unresolved=sorted(unresolved, key=plain),
    )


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


def compass(client: GraphClient, settings: Settings, path: str) -> Compass | None:
    """The note's relations around it, placed by `relations.compass`."""
    rows = client.run_named("notes/note", path=path)
    if not rows:
        return None
    row = rows[0]
    props = row["props"]
    head = {"path": props["path"], "title": props["title"], "label": row["label"], "subtype": props.get("subtype")}
    return build_compass(head, row["out_edges"], row["in_edges"], props.get("unresolved_targets") or [],
                         settings.relations.compass)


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


def ref_of(r: dict[str, Any]) -> NoteRef:
    return NoteRef(path=r["path"], title=r["title"], label=r["label"], subtype=r["subtype"])


def rank_found(rows: Rows, query: str, limit: int) -> list[NoteRef]:
    """The `notes/find` rows whose title or an alias holds every word of `query`, best match
    first, then the most linked-to."""
    if not words(query):
        return []
    ranked = []
    for r in rows:
        rank = find_rank(query, r["title"], r["aliases"] or [])
        if rank is not None:
            ranked.append((rank, -r["in_links"], r["title"], r))
    ranked.sort(key=lambda x: x[:3])
    return [ref_of(r) for *_, r in ranked[:limit]]


def find_notes(client: GraphClient, query: str, limit: int = 20) -> list[NoteRef]:
    """Notes whose title or an alias holds every word of `query`, best match first, then
    the most linked-to. About 1200 titles are ranked in Python on each call."""
    if not words(query):
        return []
    return rank_found(client.run_named("notes/find"), query, limit)


class NoteNotFound(LookupError):
    """No note has this path, title, or alias."""

    def __init__(self, ref: str, suggestions: list[NoteRef]):
        self.ref, self.suggestions = ref, suggestions
        near = "; ".join(f"{n.title} ({n.path})" for n in suggestions)
        super().__init__(f"no note is called {ref!r}" + (f". Closest titles: {near}" if near else ""))


class AmbiguousNote(LookupError):
    """Several notes have this title or alias."""

    def __init__(self, ref: str, candidates: list[NoteRef]):
        self.ref, self.candidates = ref, candidates
        listed = "; ".join(n.path for n in candidates)
        super().__init__(f"{len(candidates)} notes are called {ref!r}: {listed}. Give the path of the one you mean")


SUGGESTIONS = 5  # closest titles offered when nothing matches


def clean_ref(ref: str) -> str:
    """A reference as an agent may write it: trimmed, NFC, without [[...]] or a |display text."""
    r = nfc(ref.strip())
    if r.startswith("[[") and r.endswith("]]"):
        r = r[2:-2].split("|", 1)[0].split("#", 1)[0].strip()
    return r


def match_ref(rows: Rows, ref: str) -> NoteRef:
    """The note `ref` names, among the `notes/find` rows: its path (with or without `.md`),
    else its title or an alias in any case and with or without accents."""
    r = clean_ref(ref)
    for row in rows:
        if row["path"] in (r, f"{r}.md"):
            return ref_of(row)
    key = plain(r[:-3] if r.lower().endswith(".md") else r)
    if key:
        found = [row for row in rows if key in {plain(n) for n in [row["title"], *(row["aliases"] or [])]}]
        if len(found) == 1:
            return ref_of(found[0])
        if found:
            raise AmbiguousNote(ref, [ref_of(x) for x in sorted(found, key=lambda x: x["path"])])
    raise NoteNotFound(ref, rank_found(rows, r, SUGGESTIONS))


def resolve_note(client: GraphClient, ref: str) -> NoteRef:
    """The note a path or a title names. Raises AmbiguousNote or NoteNotFound."""
    return match_ref(client.run_named("notes/find"), ref)


def note_edges(client: GraphClient, path: str) -> NoteEdges | None:
    """A note's edges in and out by type, its unresolved links, and its chunk count."""
    found = note(client, path)
    if found is None:
        return None
    return NoteEdges(**found.model_dump(include=set(NoteEdges.model_fields)))


def note_list(client: GraphClient) -> list[NoteRow]:
    """Every note, by path. Returned whole (about 1200 rows): the app filters and sorts."""
    return [NoteRow(**{k: native(v) for k, v in r.items()}) for r in client.run_named("notes/list")]
