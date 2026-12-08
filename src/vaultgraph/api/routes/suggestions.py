"""Missing link suggestions: similar notes, the unlinked pairs, and their evaluation.

Computed from the stored chunk vectors, so no model is loaded. The all-pairs pass
takes a second or two on the real vault, so it and what is built from it are cached
in the process until a sync or an embed changes the graph stamp.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph.api.deps import state
from vaultgraph.api.models import MissingLink, MissingLinkEval, PairDetail, SimilarNote
from vaultgraph.runtime import Runtime
from vaultgraph.suggestions import missing_links as ml

router = APIRouter()


@router.get("/note/similar", response_model=list[SimilarNote])
def similar(
    path: str = Query(..., description="Vault-relative path"),
    limit: int | None = Query(None, ge=1, le=50, description="Default: suggestions.missing_links.similar_limit"),
    st: Runtime = Depends(state),
) -> list[SimilarNote]:
    return ml.similar_notes(st.client, st.settings, path, limit)


@router.get("/suggestions/missing-links", response_model=list[MissingLink])
def missing_links(st: Runtime = Depends(state)) -> list[MissingLink]:
    """Every unlinked pair at or above `min_score`, best first. Returned whole, filtered in the browser."""
    return ml.missing_link_pairs(st)


@router.get("/suggestions/pair", response_model=PairDetail)
def pair(
    a: str = Query(..., description="Vault-relative path of note A"),
    b: str = Query(..., description="Vault-relative path of note B"),
    st: Runtime = Depends(state),
) -> PairDetail:
    """One pair in full: its matching chunks and the notes linked to both."""
    try:
        return ml.pair_detail(st.client, st.settings, a, b)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@router.get("/eval/missing-links", response_model=MissingLinkEval)
def evaluation(st: Runtime = Depends(state)) -> MissingLinkEval:
    """Recall@k on the typed relations already written, each held out in turn."""
    return ml.cached_evaluation(st)
