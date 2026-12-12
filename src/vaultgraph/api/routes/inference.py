"""Logical inference: the relations the rules suggest."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vaultgraph.api.deps import client
from vaultgraph.api.models import Rule
from vaultgraph.features import inference as feature
from vaultgraph.graph.client import GraphClient

router = APIRouter()


@router.get("/knowledge/rules", response_model=list[Rule])
def rules(g: GraphClient = Depends(client)) -> list[Rule]:
    return feature.rules(g)
