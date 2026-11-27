"""Vector search over chunks: a feature function, reused later by the API and MCP `search`."""

from __future__ import annotations

from vaultgraph.embed import store
from vaultgraph.embed.embedder import EmbedError, Embedder
from vaultgraph.graph.client import GraphClient
from vaultgraph.models.lexical import ChunkHit

CANDIDATES_PER_RESULT = 5  # chunks asked of the index per note returned


class NoIndex(EmbedError):
    """Nothing to search yet."""


def search_chunks(client: GraphClient, embedder: Embedder, query: str, limit: int = 10) -> list[ChunkHit]:
    """The best-scoring chunk of each of the `limit` notes nearest to `query`."""
    if store.index_dimensions(client) is None:
        raise NoIndex("no chunk_embedding index yet: run `vaultgraph embed` first")
    store.check_model(client, embedder.model_id, embedder.dimensions)
    vector = embedder.embed_query(query)
    rows = client.run_named("embed/search", k=limit * CANDIDATES_PER_RESULT, vector=vector)
    best: dict[str, ChunkHit] = {}
    for r in rows:  # ordered by score, so the first chunk of a note is its best
        if r["path"] not in best:
            best[r["path"]] = ChunkHit(**r)
    return sorted(best.values(), key=lambda h: -h.score)[:limit]
