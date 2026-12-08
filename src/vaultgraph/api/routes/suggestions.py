"""Missing link suggestions: similar notes, the unlinked pairs, and their evaluation.

Computed from the stored chunk vectors, so no model is loaded. The all-pairs pass
takes a second or two on the real vault, so it and what is built from it are cached
in the process until a sync or an embed changes the graph stamp.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph.api.deps import AppState, state
from vaultgraph.api.models import MissingLink, MissingLinkEval, PairDetail, SimilarNote
from vaultgraph.embed import store
from vaultgraph.suggestions import missing_links as ml

router = APIRouter()

NO_INDEX = "no chunk_embedding index yet: run `vaultgraph embed` first"


def has_index(st: AppState) -> bool:
    return store.index_dimensions(st.client) is not None


def require_index(st: AppState) -> None:
    if not has_index(st):
        raise HTTPException(409, NO_INDEX)


def _pairs(st: AppState, stamp: str) -> dict[tuple[str, str], ml.Pair]:
    return st.cached("pairs", stamp, lambda: ml.all_pairs(st.client, st.settings))


def cached_missing_links(st: AppState) -> list[MissingLink]:
    """The missing links for the graph as it is now; for this route and the knowledge summary."""
    stamp = ml.graph_stamp(st.client)
    return st.cached("missing_links", stamp, lambda: ml.missing_links(st.client, st.settings, _pairs(st, stamp)))


@router.get("/note/similar", response_model=list[SimilarNote])
def similar(
    path: str = Query(..., description="Vault-relative path"),
    limit: int | None = Query(None, ge=1, le=50, description="Default: suggestions.missing_links.similar_limit"),
    st: AppState = Depends(state),
) -> list[SimilarNote]:
    require_index(st)
    found, embedded = ml.note_state(st.client, path)
    if not found:
        raise HTTPException(404, f"no note at {path}")
    return ml.similar_notes(st.client, st.settings, path, limit) if embedded else []


@router.get("/suggestions/missing-links", response_model=list[MissingLink])
def missing_links(st: AppState = Depends(state)) -> list[MissingLink]:
    """Every unlinked pair at or above `min_score`, best first. Returned whole, filtered in the browser."""
    require_index(st)
    return cached_missing_links(st)


@router.get("/suggestions/pair", response_model=PairDetail)
def pair(
    a: str = Query(..., description="Vault-relative path of note A"),
    b: str = Query(..., description="Vault-relative path of note B"),
    st: AppState = Depends(state),
) -> PairDetail:
    """One pair in full: its matching chunks and the notes linked to both."""
    require_index(st)
    if a == b:
        raise HTTPException(422, "a and b are the same note")
    try:
        return ml.pair_detail(st.client, st.settings, a, b)
    except ml.NotFound as e:
        raise HTTPException(404, str(e)) from None


@router.get("/eval/missing-links", response_model=MissingLinkEval)
def evaluation(st: AppState = Depends(state)) -> MissingLinkEval:
    """Recall@k on the typed relations already written, each held out in turn."""
    require_index(st)
    stamp = ml.graph_stamp(st.client)
    return st.cached("eval", stamp, lambda: ml.evaluate(st.client, st.settings, _pairs(st, stamp)))
