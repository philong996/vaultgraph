"""Orphans."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vaultgraph.api.deps import SubtypeParam, TypeParam, client
from vaultgraph.api.models import OrphanRow
from vaultgraph.features import orphans as feature
from vaultgraph.graph.client import GraphClient

router = APIRouter()


@router.get("/knowledge/orphans", response_model=list[OrphanRow])
def orphans(type: TypeParam = None, subtype: SubtypeParam = None, g: GraphClient = Depends(client)):
    return feature.orphans(g, type=type, subtype=subtype)
