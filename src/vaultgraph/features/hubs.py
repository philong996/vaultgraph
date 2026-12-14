"""Hub notes: PageRank over LINKS_TO, weighted by link count.

Uses a temporary in-memory GDS graph that is always dropped afterwards.
Nothing is written to the database. PageRank always runs over every note's links;
a filter by type or subtype only chooses which ranked notes are returned, and each
keeps its rank in the whole vault. `rank()` runs the algorithm; `hub_notes()` is
the feature function, its result as records.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from neo4j.exceptions import ClientError
from pydantic import BaseModel

from vaultgraph.features.common import kind
from vaultgraph.graph.client import GraphClient, load_query
from vaultgraph.models.domain import NoteLabel

GDS_MISSING = "GDS is not installed in this Neo4j"
HUB_LIMIT = 50


class HubRow(BaseModel):
    rank: int  # in the whole vault, also when the rows are filtered
    path: str
    label: str | None
    score: float
    in_links: int
    reach_2: int  # distinct notes linking here within 2 hops
    reach_3: int  # ... within 3 hops


class Hubs(BaseModel):
    rows: list[HubRow]
    error: str | None = None


@dataclass
class Ranking:
    rows: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None  # set when the ranking couldn't run, e.g. GDS is missing


def gds_available(client: GraphClient) -> bool:
    try:
        client.run_cypher(load_query("hubs/gds_version"))
    except ClientError:
        return False
    return True


def rank(
    client: GraphClient, limit: int = 50, weight: str = "count",
    type: NoteLabel | None = None, subtype: str | None = None,
) -> Ranking:
    if not gds_available(client):
        return Ranking(error=GDS_MISSING)
    if client.run_cypher(load_query("hubs/links_count"))[0]["links"] == 0:
        return Ranking()
    graph = f"vaultgraph-hubs-{uuid.uuid4().hex[:12]}"
    client.run_cypher(load_query("hubs/project"), graph=graph)
    try:
        rows = client.run_cypher(load_query("hubs/pagerank"), graph=graph, weight=weight, limit=limit,
                                 **kind(type, subtype))
    finally:
        client.run_cypher(load_query("hubs/drop"), graph=graph)
    return Ranking(rows)


def hub_notes(
    client: GraphClient, limit: int = HUB_LIMIT, type: NoteLabel | None = None, subtype: str | None = None,
) -> Hubs:
    h = rank(client, limit=limit, type=type, subtype=subtype)
    return Hubs(rows=h.rows, error=h.error)
