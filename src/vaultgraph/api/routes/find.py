"""Notes by title, for the go-to-note box."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from vaultgraph.api.deps import client
from vaultgraph.api.models import NoteRef
from vaultgraph.features import find as feature
from vaultgraph.graph.client import GraphClient

router = APIRouter()


@router.get("/notes", response_model=list[NoteRef])
def find_notes(
    q: str = Query(..., min_length=1, description="Part of a note title, any case"),
    limit: int = Query(20, ge=1, le=100),
    g: GraphClient = Depends(client),
) -> list[NoteRef]:
    return feature.find_notes(g, q, limit)
