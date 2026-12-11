"""One note, its compass, its neighbourhood, notes by title, and every note for the notes list. The note is a query parameter,
since vault paths hold `/`, spaces, and Vietnamese characters."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph import notes as note_features
from vaultgraph.api.deps import client, state
from vaultgraph.api.models import Compass, Neighbourhood, NoteDetail, NoteRef, NoteRow
from vaultgraph.graph.client import GraphClient
from vaultgraph.runtime import Runtime

router = APIRouter()


@router.get("/notes", response_model=list[NoteRef])
def find_notes(
    q: str = Query(..., min_length=1, description="Part of a note title, any case"),
    limit: int = Query(20, ge=1, le=100),
    g: GraphClient = Depends(client),
) -> list[NoteRef]:
    return note_features.find_notes(g, q, limit)


@router.get("/notes/all", response_model=list[NoteRow])
def all_notes(g: GraphClient = Depends(client)) -> list[NoteRow]:
    """Every note with its type, size, and links, for the notes list's filters."""
    return note_features.note_list(g)


@router.get("/note", response_model=NoteDetail)
def get_note(path: str = Query(..., description="Vault-relative path"), g: GraphClient = Depends(client)) -> NoteDetail:
    found = note_features.note(g, path)
    if found is None:
        raise HTTPException(404, f"no note at {path}")
    return found


@router.get("/note/compass", response_model=Compass)
def note_compass(path: str = Query(..., description="Vault-relative path"), st: Runtime = Depends(state)) -> Compass:
    """The note's relations placed around it: north, south, west, east, and the links on no side."""
    found = note_features.compass(st.client, st.settings, path)
    if found is None:
        raise HTTPException(404, f"no note at {path}")
    return found


@router.get("/neighbourhood", response_model=Neighbourhood)
def neighbourhood(
    path: str = Query(..., description="Vault-relative path"),
    hops: int = Query(1, ge=1, le=2),
    limit: int = Query(150, ge=10, le=500),
    g: GraphClient = Depends(client),
) -> Neighbourhood:
    found = note_features.neighbourhood(g, path, hops, limit)
    if found is None:
        raise HTTPException(404, f"no note at {path}")
    return found
