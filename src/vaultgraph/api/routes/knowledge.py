"""The knowledge features: a summary, and one endpoint per feature."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from vaultgraph.api.deps import client, state
from vaultgraph.api.models import (
    Hierarchy, Hubs, KnowledgeSummary, MostWantedRow, OpenQuestionRow, OrphanRow, ReadingGapRow, Rule,
)
from vaultgraph.graph.client import GraphClient
from vaultgraph.reports import knowledge
from vaultgraph.runtime import Runtime

router = APIRouter(prefix="/knowledge")


@router.get("/summary", response_model=KnowledgeSummary)
def summary(st: Runtime = Depends(state)) -> KnowledgeSummary:
    return knowledge.current_summary(st)


@router.get("/most-wanted", response_model=list[MostWantedRow])
def most_wanted(g: GraphClient = Depends(client)):
    return knowledge.most_wanted(g)


@router.get("/orphans", response_model=list[OrphanRow])
def orphans(g: GraphClient = Depends(client)):
    return knowledge.orphans(g)


@router.get("/reading-gap", response_model=list[ReadingGapRow])
def reading_gap(st: Runtime = Depends(state)):
    return knowledge.reading_gap(st.client, st.settings)


@router.get("/open-questions", response_model=list[OpenQuestionRow])
def open_questions(g: GraphClient = Depends(client)):
    return knowledge.open_questions(g)


@router.get("/hubs", response_model=Hubs)
def hubs(limit: int = Query(knowledge.HUB_LIMIT, ge=1, le=200), g: GraphClient = Depends(client)) -> Hubs:
    return knowledge.hub_notes(g, limit)


@router.get("/hierarchy", response_model=Hierarchy)
def hierarchy(
    path: str | None = Query(None, description="Only the trees that contain this note"),
    g: GraphClient = Depends(client),
) -> Hierarchy:
    return knowledge.hierarchy(g, path)


@router.get("/rules", response_model=list[Rule])
def rules(g: GraphClient = Depends(client)) -> list[Rule]:
    return knowledge.rules(g)
