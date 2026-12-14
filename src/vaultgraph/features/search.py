"""Search over chunks: by meaning (vector index) and by words (full-text index).

`search_chunks()` (by meaning) is called through the `Runtime`, which holds the
embedding model; `search_text()` (by words) needs no model.

Both can keep one type or subtype of note. The indexes return their best chunks over
every note, and filtering those afterwards would leave a page short when the type
holds few of the chunks (Evergreen notes hold about a fifth). So with a filter, every
chunk of the matching notes is scored exactly by meaning, and every chunk matching the
words is read by words; with the vault's few thousand chunks that takes well under a
second.
"""

from __future__ import annotations

import re

from vaultgraph.features.common import any_kind, kind
from vaultgraph.graph import store
from vaultgraph.embedding.embedder import EmbedError, Embedder
from vaultgraph.graph.client import GraphClient
from vaultgraph.models.domain import NoteLabel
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


def search_chunks(
    client: GraphClient, embedder: Embedder, query: str, limit: int = 10,
    type: NoteLabel | None = None, subtype: str | None = None,
) -> list[ChunkHit]:
    """The best-scoring chunk of each of the `limit` notes nearest to `query`, among the
    notes of `type` and `subtype` when given."""
    if store.index_dimensions(client) is None:
        raise NoIndex("no chunk_embedding index yet: run `vaultgraph embed` first")
    store.check_model(client, embedder.model_id, embedder.dimensions)
    vector = embedder.embed_query(query)
    k = kind(type, subtype)
    if any_kind(k):
        rows = client.run_named("search/vector", k=limit * CANDIDATES_PER_RESULT, vector=vector)
    else:
        rows = client.run_named("search/vector_kind", vector=vector, **k)
    return best_per_note(rows, limit)


def lucene_query(text: str) -> str:
    """Every word required (`+word`), in any order, with Lucene syntax escaped.

    In the search form of the index (text.words(): lower-cased, no accents), so
    AND / OR / NOT are words, not operators, and "cà phê" and "ca phe" are the same query.
    """
    escaped = (LUCENE_SPECIAL.sub(r"\\\1", w) for w in words(text))
    return " ".join("+" + w for w in escaped)


def search_text(
    client: GraphClient, query: str, limit: int = 10,
    type: NoteLabel | None = None, subtype: str | None = None,
) -> list[ChunkHit]:
    """The best-matching chunk of each of the `limit` notes whose chunks contain the query's
    words, among the notes of `type` and `subtype` when given."""
    q = lucene_query(query)
    if not q:
        return []
    k = kind(type, subtype)
    if any_kind(k):
        rows = client.run_named("search/text", query=q, k=limit * CANDIDATES_PER_RESULT)
    else:
        rows = client.run_named("search/text_kind", query=q, **k)
    return best_per_note(rows, limit)
