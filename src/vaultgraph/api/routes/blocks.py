"""Blocks: each block of a note next to the notes that already hold its idea, and the evaluation
behind `blocks.min_score`. Computed from the stored chunk vectors, so no model is loaded."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from vaultgraph.api.deps import state
from vaultgraph.api.models import BlocksEval, NoteBlocks
from vaultgraph.runtime import Runtime
from vaultgraph.suggestions import blocks as bl

router = APIRouter()


@router.get("/note/blocks", response_model=NoteBlocks)
def note_blocks(path: str = Query(..., description="Vault-relative path"), st: Runtime = Depends(state)) -> NoteBlocks:
    """Each block of the note with its state (linked, short, similar, new) and its closest notes."""
    return bl.note_blocks(st.client, st.settings, path)


@router.get("/eval/blocks", response_model=BlocksEval)
def evaluation(st: Runtime = Depends(state)) -> BlocksEval:
    """How often the vectors alone rank first the note a block already links; sets min_score."""
    return bl.cached_evaluation(st)
