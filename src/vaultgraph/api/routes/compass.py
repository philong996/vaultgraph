"""A note's compass. The note is a query parameter, since vault paths hold `/`,
spaces, and Vietnamese characters."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph.api.deps import state
from vaultgraph.api.models import Compass
from vaultgraph.features import compass as feature
from vaultgraph.runtime import Runtime

router = APIRouter()


@router.get("/note/compass", response_model=Compass)
def note_compass(path: str = Query(..., description="Vault-relative path"), st: Runtime = Depends(state)) -> Compass:
    """The note's relations placed around it: north, south, west, east, and the links on no side."""
    found = feature.compass(st.client, st.settings, path)
    if found is None:
        raise HTTPException(404, f"no note at {path}")
    return found
