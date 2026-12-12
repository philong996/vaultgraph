"""One note, and every note for the notes list. The note is a query parameter, since
vault paths hold `/`, spaces, and Vietnamese characters."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph.api.deps import client
from vaultgraph.api.models import NoteDetail, NoteRow
from vaultgraph.features import note as feature
from vaultgraph.graph.client import GraphClient

router = APIRouter()


@router.get("/notes/all", response_model=list[NoteRow])
def all_notes(g: GraphClient = Depends(client)) -> list[NoteRow]:
    """Every note with its type, size, and links, for the notes list's filters."""
    return feature.note_list(g)


@router.get("/note", response_model=NoteDetail)
def get_note(path: str = Query(..., description="Vault-relative path"), g: GraphClient = Depends(client)) -> NoteDetail:
    found = feature.note(g, path)
    if found is None:
        raise HTTPException(404, f"no note at {path}")
    return found
