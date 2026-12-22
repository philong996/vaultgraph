"""Bridge notes, cached in the process until a sync changes the graph stamp."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vaultgraph.api.deps import state
from vaultgraph.api.models import BridgeNotes
from vaultgraph.features import bridge_notes as feature
from vaultgraph.runtime import Runtime

router = APIRouter()


@router.get("/knowledge/bridge-notes", response_model=BridgeNotes)
def bridge_notes(st: Runtime = Depends(state)) -> BridgeNotes:
    """Every note linked to another topic, those on most shortest paths first. Returned whole, filtered in the browser."""
    return feature.cached_bridge_notes(st)
