"""Graph health: counts, checks, and duplicate titles."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vaultgraph.api.deps import state
from vaultgraph.api.models import GraphHealth
from vaultgraph.features import graph_health
from vaultgraph.runtime import Runtime

router = APIRouter()


@router.get("/graph-health", response_model=GraphHealth)
def get_graph_health(st: Runtime = Depends(state)) -> GraphHealth:
    return graph_health.report(st.client, st.settings)
