"""Search over chunks, by meaning (the vector index) or by words (the full-text index)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from vaultgraph.api.deps import state
from vaultgraph.runtime import Runtime
from vaultgraph.api.models import ChunkHit
from vaultgraph.features.search import search_text

router = APIRouter()


@router.get("/search", response_model=list[ChunkHit])
def search(
    q: str = Query(..., min_length=1),
    mode: Literal["vector", "text"] = "vector",
    limit: int = Query(10, ge=1, le=50),
    st: Runtime = Depends(state),
) -> list[ChunkHit]:
    if mode == "text":
        return search_text(st.client, q, limit)
    return st.search_chunks(q, limit)
