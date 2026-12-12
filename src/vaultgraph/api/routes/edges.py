"""Every note-to-note edge, for the Edges page."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vaultgraph.features import edges as edge_features
from vaultgraph.api.deps import state
from vaultgraph.runtime import Runtime
from vaultgraph.api.models import EdgeRow

router = APIRouter()


@router.get("/edges/all", response_model=list[EdgeRow])
def all_edges(st: Runtime = Depends(state)) -> list[EdgeRow]:
    """Every edge between two notes, with both notes and the edge's properties."""
    return edge_features.edge_list(st.client, st.settings)
