"""Hub notes: PageRank over LINKS_TO, weighted by link count.

Uses a temporary in-memory GDS graph that is always dropped afterwards.
Nothing is written to the database.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from neo4j.exceptions import ClientError

from vaultgraph.graph.client import GraphClient, load_query

GDS_MISSING = "GDS is not installed in this Neo4j"


@dataclass
class Hubs:
    rows: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None  # set when the ranking couldn't run, e.g. GDS is missing


def gds_available(client: GraphClient) -> bool:
    try:
        client.run_cypher(load_query("hubs/gds_version"))
    except ClientError:
        return False
    return True


def rank(client: GraphClient, limit: int = 50, weight: str = "count") -> Hubs:
    if not gds_available(client):
        return Hubs(error=GDS_MISSING)
    if client.run_cypher(load_query("hubs/links_count"))[0]["links"] == 0:
        return Hubs()
    graph = f"vaultgraph-hubs-{uuid.uuid4().hex[:12]}"
    client.run_cypher(load_query("hubs/project"), graph=graph)
    try:
        rows = client.run_cypher(load_query("hubs/pagerank"), graph=graph, weight=weight, limit=limit)
    finally:
        client.run_cypher(load_query("hubs/drop"), graph=graph)
    return Hubs([{"rank": i, **r} for i, r in enumerate(rows, start=1)])
