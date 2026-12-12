"""A note's neighbourhood: the notes and edges within one or two hops, for the graph view.

The breadth-first expansion is pure, so it can be tested without Neo4j.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

from pydantic import BaseModel

from vaultgraph.features.common import NoteRef, Rows
from vaultgraph.graph.client import GraphClient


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


def neighbourhood(client: GraphClient, path: str, hops: int = 1, limit: int = 150) -> Neighbourhood | None:
    found = client.run_named("neighbourhood/refs", paths=[path])
    if not found:
        return None
    center = NoteRef(**found[0])
    ring, refs, truncated = expand(path, hops, limit, lambda ps: client.run_named("neighbourhood/neighbours", paths=ps))
    refs[path] = center
    nodes = [GraphNode(**refs[p].model_dump(), ring=r) for p, r in sorted(ring.items(), key=lambda kv: (kv[1], kv[0]))]
    edges = [GraphEdge(**e) for e in client.run_named("neighbourhood/edges_between", paths=list(ring))]
    return Neighbourhood(center=path, nodes=nodes, edges=edges, truncated=truncated)
