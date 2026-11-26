"""Write a sync's changes to Neo4j in one transaction (specs/01-graph-build/spec.md, Load)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from neo4j import ManagedTransaction

from vaultgraph.graph.client import GraphClient, load_query
from vaultgraph.graph.rows import LoadPlan


class LoadError(RuntimeError):
    """The load was rolled back; the graph is as it was before the sync."""


@dataclass
class LoadStats:
    deleted: int = 0
    upserted: int = 0
    rebuilt: int = 0
    edges: int = 0


def too_many_deletes(removed: int, stored: int) -> bool:
    """The delete guard: more than 10 notes and more than 20% of the stored notes."""
    return removed > max(10, 0.2 * stored)


def load(client: GraphClient, plan: LoadPlan, synced_at: datetime | None = None) -> LoadStats:
    if plan.empty:
        return LoadStats()
    synced_at = synced_at or datetime.now(timezone.utc)

    def work(tx: ManagedTransaction) -> LoadStats:
        tx.run(load_query("load/delete_notes"), paths=plan.delete).consume()
        tx.run(load_query("load/upsert_notes"), rows=plan.nodes, synced_at=synced_at).consume()
        tx.run(load_query("load/delete_out_edges"), paths=plan.rebuild).consume()
        written = tx.run(load_query("load/create_edges"), rows=plan.edges).single()["n"]
        if written != len(plan.edges):
            # Raising inside the transaction function rolls everything back.
            raise LoadError(f"wrote {written} of {len(plan.edges)} edges: an edge endpoint is missing")
        return LoadStats(len(plan.delete), len(plan.nodes), len(plan.rebuild), written)

    return client.write(work)
