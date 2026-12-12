"""Open questions."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vaultgraph.api.deps import client
from vaultgraph.api.models import OpenQuestionRow
from vaultgraph.features import open_questions as feature
from vaultgraph.graph.client import GraphClient

router = APIRouter()


@router.get("/knowledge/open-questions", response_model=list[OpenQuestionRow])
def open_questions(g: GraphClient = Depends(client)):
    return feature.open_questions(g)
