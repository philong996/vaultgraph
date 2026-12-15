"""Topic clusters, cached in the process until a sync changes the graph stamp."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vaultgraph.api.deps import state
from vaultgraph.api.models import TopicClusters
from vaultgraph.features import topic_clusters as feature
from vaultgraph.runtime import Runtime

router = APIRouter()


@router.get("/knowledge/topic-clusters", response_model=TopicClusters)
def topic_clusters(st: Runtime = Depends(state)) -> TopicClusters:
    """Every topic with its notes, the largest first. Returned whole, filtered in the browser."""
    return feature.cached_topic_clusters(st)
