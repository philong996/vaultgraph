"""Relationship explanation: the shortest paths between two notes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph.api.deps import state
from vaultgraph.runtime import Runtime
from vaultgraph.api.models import PathExplanation
from vaultgraph.config import PATH_QUERY_HOPS
from vaultgraph.features import relationship as path_feature

router = APIRouter()


@router.get("/path", response_model=PathExplanation)
def path(
    a: str = Query(..., description="Vault-relative path of one note"),
    b: str = Query(..., description="Vault-relative path of the other note"),
    hops: int | None = Query(None, ge=1, le=PATH_QUERY_HOPS, description="Longest path shown; default: paths.max_hops"),
    st: Runtime = Depends(state),
) -> PathExplanation:
    """How two notes are connected: the shortest paths over every note-to-note edge, typed steps first."""
    if a == b:
        raise HTTPException(422, "a and b are the same note")
    try:
        return path_feature.explain_path(st.client, st.settings, a, b, hops)
    except path_feature.NotFound as e:
        raise HTTPException(404, str(e)) from None
