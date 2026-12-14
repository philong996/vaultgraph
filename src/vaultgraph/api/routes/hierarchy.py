"""Hierarchy: the tree index, one note's place in the trees, and the search for a note."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph.api.deps import state
from vaultgraph.api.models import HierarchyFocus, HierarchyHit, HierarchyIndex
from vaultgraph.features import hierarchy as feature
from vaultgraph.features.hierarchy import MAX_DEPTH
from vaultgraph.runtime import Runtime

router = APIRouter()


@router.get("/knowledge/hierarchy", response_model=HierarchyIndex)
def hierarchy_index(st: Runtime = Depends(state)) -> HierarchyIndex:
    """One row per tree, largest first, and the cycles."""
    return feature.hierarchy_index(st.client, st.settings)


@router.get("/knowledge/hierarchy/focus", response_model=HierarchyFocus)
def hierarchy_focus(
    path: str = Query(..., description="Vault-relative path"),
    root: str | None = Query(None, description="The tree to show; the largest one when left out or not the note's"),
    down: int | None = Query(None, ge=1, le=MAX_DEPTH, description="Levels below the note; leave out for every level"),
    st: Runtime = Depends(state),
) -> HierarchyFocus:
    """Where a note sits: its paths from each root, and the notes below it."""
    found = feature.hierarchy_focus(st.client, st.settings, path, root, down)
    if found is None:
        raise HTTPException(404, f"no note at {path}")
    return found


@router.get("/knowledge/hierarchy/search", response_model=list[HierarchyHit])
def hierarchy_search(
    q: str = Query(..., min_length=1, description="Part of a note title, any case, accents optional"),
    limit: int = Query(8, ge=1, le=50),
    st: Runtime = Depends(state),
) -> list[HierarchyHit]:
    """Notes by title, those in a tree first, each with its place."""
    return feature.hierarchy_search(st.client, st.settings, q, limit)
