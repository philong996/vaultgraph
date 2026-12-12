"""Open questions: question notes with no argument or theory linked yet."""

from __future__ import annotations

from pydantic import BaseModel

from vaultgraph.features.common import Rows
from vaultgraph.graph.client import GraphClient


class OpenQuestionRow(BaseModel):
    path: str
    links: int
    words: int


def open_questions(client: GraphClient) -> Rows:
    return client.run_named("open_questions/questions")
