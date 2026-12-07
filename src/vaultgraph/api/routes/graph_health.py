"""Graph health: counts, checks, and duplicate titles."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vaultgraph.api.deps import AppState, state
from vaultgraph.api.models import Check, GraphHealth
from vaultgraph.reports import graph_health

router = APIRouter()


@router.get("/graph-health", response_model=GraphHealth)
def get_graph_health(st: AppState = Depends(state)) -> GraphHealth:
    h = graph_health.collect(st.client, st.settings)
    return GraphHealth(
        last_synced_at=h.last_synced_at,
        notes=h.totals.get("notes", 0),
        empty_notes=h.totals.get("empty_notes", 0),
        edges=sum(r["edges"] for r in h.edges),
        unresolved_targets=h.unresolved_distinct,
        by_label=h.by_label,
        by_subtype=h.by_subtype,
        edges_by_type=h.edges,
        checks=[
            Check(name=name, title=title, passed=not h.checks.get(name), rows=h.checks.get(name, []))
            for name, title in graph_health.CHECKS.items()
        ],
        duplicate_titles=h.duplicate_titles,
    )
