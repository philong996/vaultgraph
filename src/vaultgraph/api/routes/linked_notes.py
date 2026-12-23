"""A note's linked notes and the topics they reach. The note is a query parameter, since vault
paths hold `/`, spaces, and Vietnamese characters."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph.api.deps import state
from vaultgraph.api.models import LinkedNotes
from vaultgraph.features import linked_notes as feature
from vaultgraph.runtime import Runtime

router = APIRouter()


@router.get("/note/linked", response_model=LinkedNotes)
def linked_notes(path: str = Query(..., description="Vault-relative path"), st: Runtime = Depends(state)) -> LinkedNotes:
    """Each note linked with this one, once: how they relate, where the link is written, and its topic."""
    found = feature.linked_notes(st, path)
    if found is None:
        raise HTTPException(404, f"no note at {path}")
    return found
