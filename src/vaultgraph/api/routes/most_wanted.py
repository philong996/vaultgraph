"""Most-wanted notes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vaultgraph.api.deps import client
from vaultgraph.api.models import MostWantedRow
from vaultgraph.features import most_wanted as feature
from vaultgraph.graph.client import GraphClient

router = APIRouter()


@router.get("/knowledge/most-wanted", response_model=list[MostWantedRow])
def most_wanted(g: GraphClient = Depends(client)):
    return feature.most_wanted(g)
