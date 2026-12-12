"""Hierarchy: the trees, their cycles, and the notes with several parents."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from vaultgraph.api.deps import client
from vaultgraph.api.models import Hierarchy
from vaultgraph.features import hierarchy as feature
from vaultgraph.graph.client import GraphClient

router = APIRouter()


@router.get("/knowledge/hierarchy", response_model=Hierarchy)
def hierarchy(
    path: str | None = Query(None, description="Only the trees that contain this note"),
    g: GraphClient = Depends(client),
) -> Hierarchy:
    return feature.hierarchy(g, path)
