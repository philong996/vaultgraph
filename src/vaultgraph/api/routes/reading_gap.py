"""Reading gap: the Literature notes to turn into Evergreen notes, each block of a note next
to the notes that already hold its idea, and the evaluation behind `blocks.min_score`.
Blocks come from the stored chunk vectors, so no model is loaded."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from vaultgraph.api.deps import state
from vaultgraph.api.models import BlocksEval, NoteBlocks, ReadingGapRow
from vaultgraph.runtime import Runtime
from vaultgraph.features import reading_gap as feature

router = APIRouter()


@router.get("/knowledge/reading-gap", response_model=list[ReadingGapRow])
def reading_gap(st: Runtime = Depends(state)):
    return feature.reading_gap(st.client, st.settings)


@router.get("/note/blocks", response_model=NoteBlocks)
def note_blocks(path: str = Query(..., description="Vault-relative path"), st: Runtime = Depends(state)) -> NoteBlocks:
    """Each block of the note with its state (linked, short, similar, new) and its closest notes."""
    return feature.note_blocks(st.client, st.settings, path)


@router.get("/eval/blocks", response_model=BlocksEval)
def evaluation(st: Runtime = Depends(state)) -> BlocksEval:
    """How often the vectors alone rank first the note a block already links; sets min_score."""
    return feature.cached_evaluation(st)
