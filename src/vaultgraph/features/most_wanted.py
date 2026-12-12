"""Most-wanted notes: link targets no note answers, ranked by how many notes link to them."""

from __future__ import annotations

from pydantic import BaseModel

from vaultgraph.features.common import Rows
from vaultgraph.graph.client import GraphClient


class MostWantedRow(BaseModel):
    target: str
    notes: int
    sources: list[str]


def most_wanted(client: GraphClient) -> Rows:
    return client.run_named("most_wanted/targets")
