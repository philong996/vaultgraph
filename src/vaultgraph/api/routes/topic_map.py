"""Topic map: the links between topics, cached in the process until a sync changes the graph stamp."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from vaultgraph.api.deps import state
from vaultgraph.api.models import TopicEdgeDetail, TopicMap
from vaultgraph.features import topic_map as feature
from vaultgraph.runtime import Runtime

router = APIRouter()


@router.get("/knowledge/topic-map", response_model=TopicMap)
def topic_map(st: Runtime = Depends(state)) -> TopicMap:
    """Every topic, the largest first, and every two linked topics, the strongest first."""
    return feature.cached_topic_map(st)


@router.get("/knowledge/topic-map/edge", response_model=TopicEdgeDetail)
def topic_map_edge(
    a: str = Query(..., description="Vault-relative path of any note in one topic"),
    b: str = Query(..., description="Vault-relative path of any note in the other topic"),
    st: Runtime = Depends(state),
) -> TopicEdgeDetail:
    """What joins two topics: the note pairs, typed relations first, the notes in most of them, and their subtopics."""
    try:
        return feature.explain_topic_edge(st, a, b)
    except feature.NotFound as e:
        raise HTTPException(404, str(e)) from None
