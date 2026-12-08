"""Relationship explanation: how two notes are connected by the edges you wrote.

`explain_path()` finds the shortest paths between two notes over every note-to-note
edge, in either direction. Typed relations alone almost never join two notes on the
real vault, so plain links count too, and paths with more typed steps come first.
Paths through the same notes are one path; each step lists every edge between its
two notes with the line or section it was written in. No model, nothing written.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from pydantic import BaseModel

from vaultgraph.config import Settings
from vaultgraph.edges import frontmatter_fields
from vaultgraph.graph.client import GraphClient
from vaultgraph.graph.rows import LINKS_TO
from vaultgraph.notes import NoteRef
from vaultgraph.text import relation_name, relation_type

# Chains asked of allShortestPaths: the real vault has 72 at most for one pair.
CHAIN_LIMIT = 200


class StepEdge(BaseModel):
    type: str  # e.g. BELONG_TO
    relation: str  # as the vault writes it: belong-to, links-to, authored-by
    forward: bool  # written from the step's first note to its second
    evidence: str | None = None  # typed relations: the line it is written on
    sections: list[str] = []  # links: the heading paths, or "frontmatter: <field>"
    field: str | None = None  # frontmatter edges: the field


class PathStep(BaseModel):
    source: NoteRef  # in walking order, from A towards B
    target: NoteRef
    edges: list[StepEdge]


class NotePath(BaseModel):
    notes: list[NoteRef]
    steps: list[PathStep]
    typed_steps: int  # steps with at least one edge other than LINKS_TO


class PathExplanation(BaseModel):
    a: NoteRef
    b: NoteRef
    hops: int  # the longest path asked for
    search_hops: int  # how far the distance is looked for (paths.search_hops)
    distance: int | None  # steps on the shortest path, up to paths.search_hops; None: no path
    paths: list[NotePath]  # the shortest paths, when distance <= hops; typed-richest first
    more_paths: int  # shortest paths left out beyond paths.max_paths
    typed_path: NotePath | None  # a shortest path of typed relations only, when not among `paths`
    a_linked: bool  # whether each end has any note-to-note edge
    b_linked: bool


class NotFound(LookupError):
    """A path given is not a note."""


# --- Pure helpers ----------------------------------------------------------------


def edge_types(settings: Settings) -> list[str]:
    """Every note-to-note relationship type: links, the typed relation vocabulary, frontmatter edges."""
    vocabulary = [relation_type(v) for v in settings.relations.vocabulary]
    return list(dict.fromkeys([LINKS_TO, *vocabulary, *frontmatter_fields(settings)]))


def typed_types(settings: Settings) -> list[str]:
    return [t for t in edge_types(settings) if t != LINKS_TO]


def step_edges(rows: list[dict[str, Any]], first: str, fields: dict[str, str]) -> list[StepEdge]:
    """The edges of one step, `first` being the note the walk comes from. A LINKS_TO is left
    out where another edge joins the same notes in the same direction: every typed relation
    and frontmatter link also writes one, and the Edges page shows such a pair once."""
    typed_dirs = {(r["source"], r["target"]) for r in rows if r["type"] != LINKS_TO}
    kept = [r for r in rows if r["type"] != LINKS_TO or (r["source"], r["target"]) not in typed_dirs]
    kept.sort(key=lambda r: (r["type"] == LINKS_TO, r["type"], r["source"] != first))
    return [
        StepEdge(
            type=r["type"],
            relation=relation_name(r["type"]),
            forward=r["source"] == first,
            evidence=r.get("evidence"),
            sections=r.get("sections") or [],
            field=fields.get(r["type"]),
        )
        for r in kept
    ]


def build_path(
    chain: list[str],
    edges: dict[frozenset[str], list[dict[str, Any]]],
    notes: dict[str, NoteRef],
    fields: dict[str, str],
) -> NotePath:
    """A chain of note paths into steps, each with its edges (keyed by the step's two notes)."""
    steps = []
    for x, y in zip(chain, chain[1:]):
        steps.append(PathStep(source=notes[x], target=notes[y], edges=step_edges(edges.get(frozenset((x, y)), []), x, fields)))
    typed = sum(any(e.type != LINKS_TO for e in s.edges) for s in steps)
    return NotePath(notes=[notes[p] for p in chain], steps=steps, typed_steps=typed)


def rank_paths(paths: list[NotePath], max_paths: int) -> tuple[list[NotePath], int]:
    """The paths with more typed steps first, then by their notes' paths; the first `max_paths`
    and how many were left out."""
    ranked = sorted(paths, key=lambda p: (-p.typed_steps, [n.path for n in p.notes]))
    return ranked[:max_paths], max(0, len(ranked) - max_paths)


def note_ref(r: dict[str, Any]) -> NoteRef:
    return NoteRef(path=r["path"], title=r["title"], label=r["label"], subtype=r["subtype"])


# --- Feature function --------------------------------------------------------------


def explain_path(client: GraphClient, settings: Settings, a: str, b: str, hops: int | None = None) -> PathExplanation:
    """The shortest paths between notes `a` and `b`, up to `hops` steps (default paths.max_hops)."""
    cfg = settings.paths
    hops = cfg.max_hops if hops is None else hops
    if not 1 <= hops <= cfg.search_hops:
        raise ValueError(f"hops must be between 1 and {cfg.search_hops}")
    if a == b:
        raise ValueError("a and b are the same note")
    types = edge_types(settings)
    ends = {r["path"]: r for r in client.run_named("paths/notes", paths=[a, b], types=types)}
    for p in (a, b):
        if p not in ends:
            raise NotFound(f"no note at {p}")

    chains = [r["chain"] for r in client.run_named("paths/shortest", a=a, b=b, types=types, limit=CHAIN_LIMIT)]
    distance = len(chains[0]) - 1 if chains else None
    if distance is None or distance > hops:
        chains = []
    typed_rows = client.run_named("paths/typed", a=a, b=b, types=typed_types(settings)) if chains else []
    typed_chain = typed_rows[0]["chain"] if typed_rows and len(typed_rows[0]["chain"]) - 1 <= hops else None

    paths: list[NotePath] = []
    more = 0
    typed_path = None
    if chains:
        fields = frontmatter_fields(settings)
        all_chains = chains + ([typed_chain] if typed_chain else [])
        notes = {r["path"]: note_ref(r) for r in client.run_named(
            "paths/notes", paths=sorted({p for c in all_chains for p in c}), types=types)}
        steps = sorted({tuple(sorted((x, y))) for c in all_chains for x, y in zip(c, c[1:])})
        edges: dict[frozenset[str], list[dict[str, Any]]] = defaultdict(list)
        for r in client.run_named("paths/steps", steps=[list(s) for s in steps], types=types):
            edges[frozenset((r["a"], r["b"]))].append(r)
        paths, more = rank_paths([build_path(c, edges, notes, fields) for c in chains], cfg.max_paths)
        if typed_chain and typed_chain not in [[n.path for n in p.notes] for p in paths]:
            typed_path = build_path(typed_chain, edges, notes, fields)

    return PathExplanation(
        a=note_ref(ends[a]), b=note_ref(ends[b]), hops=hops, search_hops=cfg.search_hops, distance=distance,
        paths=paths, more_paths=more, typed_path=typed_path,
        a_linked=ends[a]["linked"], b_linked=ends[b]["linked"],
    )
