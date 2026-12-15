"""System status. Always 200, so the app can show what is missing."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from neo4j.exceptions import AuthError, ServiceUnavailable, SessionExpired

from vaultgraph.features.common import gds_available
from vaultgraph.api.deps import state
from vaultgraph.runtime import Runtime
from vaultgraph.api.models import Health
from vaultgraph.graph import store
from vaultgraph.features.graph_health import last_synced

router = APIRouter()


@router.get("/health", response_model=Health)
def health(st: Runtime = Depends(state)) -> Health:
    s = st.settings
    h = Health(
        neo4j=False, neo4j_uri=s.neo4j.uri, vault=str(s.vault.path), vault_name=s.vault.path.name,
        embedder_loaded=st.embedder_loaded,
    )
    g = st.client
    try:
        g.verify()
        h.neo4j = True
        h.notes = g.run_named("graph_health/note_totals")[0]["notes"]
        h.chunks = store.chunk_count(g)
        h.vector_index = store.index_dimensions(g) is not None
        h.last_synced_at = last_synced(g)
        h.gds = gds_available(g)
    except (ServiceUnavailable, SessionExpired, AuthError) as e:
        h.neo4j = False
        h.error = f"Neo4j is not reachable at {s.neo4j.uri} ({type(e).__name__})"
    return h
