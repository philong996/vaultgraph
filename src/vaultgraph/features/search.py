"""Search over chunks: by meaning (vector index) and by words (full-text index).

`search_chunks()` (by meaning) is called through the `Runtime`, which holds the
embedding model; `search_text()` (by words) needs no model.
"""

from __future__ import annotations

import re

from vaultgraph.graph import store
from vaultgraph.embedding.embedder import EmbedError, Embedder
from vaultgraph.graph.client import GraphClient
from vaultgraph.models.lexical import ChunkHit
from vaultgraph.text import words

CANDIDATES_PER_RESULT = 5  # chunks asked of the index per note returned

# Lucene query syntax: escaped so a query is searched as words, e.g. `C++ (book)`.
LUCENE_SPECIAL = re.compile(r'([+\-!(){}\[\]^"~*?:\\/&|])')


class NoIndex(EmbedError):
    """Nothing to search yet."""


def best_per_note(rows: list[dict], limit: int) -> list[ChunkHit]:
    """The best-scoring chunk of each note, the `limit` best notes."""
    best: dict[str, ChunkHit] = {}
    for r in rows:
        hit = ChunkHit(**r)
        if r["path"] not in best or hit.score > best[r["path"]].score:
            best[r["path"]] = hit
    return sorted(best.values(), key=lambda h: -h.score)[:limit]


def search_chunks(client: GraphClient, embedder: Embedder, query: str, limit: int = 10) -> list[ChunkHit]:
    """The best-scoring chunk of each of the `limit` notes nearest to `query`."""
    if store.index_dimensions(client) is None:
        raise NoIndex("no chunk_embedding index yet: run `vaultgraph embed` first")
    store.check_model(client, embedder.model_id, embedder.dimensions)
    vector = embedder.embed_query(query)
    rows = client.run_named("search/vector", k=limit * CANDIDATES_PER_RESULT, vector=vector)
    return best_per_note(rows, limit)


def lucene_query(text: str) -> str:
    """Every word required (`+word`), in any order, with Lucene syntax escaped.

    In the search form of the index (text.words(): lower-cased, no accents), so
    AND / OR / NOT are words, not operators, and "cà phê" and "ca phe" are the same query.
    """
    escaped = (LUCENE_SPECIAL.sub(r"\\\1", w) for w in words(text))
    return " ".join("+" + w for w in escaped)


def search_text(client: GraphClient, query: str, limit: int = 10) -> list[ChunkHit]:
    """The best-matching chunk of each of the `limit` notes whose chunks contain the query's words."""
    q = lucene_query(query)
    if not q:
        return []
    rows = client.run_named("search/text", query=q, k=limit * CANDIDATES_PER_RESULT)
    return best_per_note(rows, limit)
