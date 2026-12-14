"""Hub notes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from vaultgraph.api.deps import SubtypeParam, TypeParam, client
from vaultgraph.api.models import Hubs
from vaultgraph.features import hubs as feature
from vaultgraph.graph.client import GraphClient

router = APIRouter()


@router.get("/knowledge/hubs", response_model=Hubs)
def hubs(
    limit: int = Query(feature.HUB_LIMIT, ge=1, le=200),
    type: TypeParam = None,
    subtype: SubtypeParam = None,
    g: GraphClient = Depends(client),
) -> Hubs:
    """The most central notes; `rank` is the rank in the whole vault, also when filtered."""
    return feature.hub_notes(g, limit, type, subtype)
