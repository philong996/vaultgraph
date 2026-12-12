"""A note's neighbourhood, for the graph view."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph.api.deps import client
from vaultgraph.api.models import Neighbourhood
from vaultgraph.features import neighbourhood as feature
from vaultgraph.graph.client import GraphClient

router = APIRouter()


@router.get("/neighbourhood", response_model=Neighbourhood)
def neighbourhood(
    path: str = Query(..., description="Vault-relative path"),
    hops: int = Query(1, ge=1, le=2),
    limit: int = Query(150, ge=10, le=500),
    g: GraphClient = Depends(client),
) -> Neighbourhood:
    found = feature.neighbourhood(g, path, hops, limit)
    if found is None:
        raise HTTPException(404, f"no note at {path}")
    return found
