"""Search over chunks, by meaning (the vector index) or by words (the full-text index)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from vaultgraph.api.deps import AppState, state
from vaultgraph.api.models import ChunkHit
from vaultgraph.embed.search import search_chunks, search_text

router = APIRouter()


@router.get("/search", response_model=list[ChunkHit])
def search(
    q: str = Query(..., min_length=1),
    mode: Literal["vector", "text"] = "vector",
    limit: int = Query(10, ge=1, le=50),
    st: AppState = Depends(state),
) -> list[ChunkHit]:
    if mode == "text":
        return search_text(st.client, q, limit)
    embedder = st.embedder()
    with st.search_lock:
        hits = search_chunks(st.client, embedder, q, limit)
    st.embedder_loaded = True
    return hits
