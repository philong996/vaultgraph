from __future__ import annotations

import pytest


@pytest.fixture
def fake_graph_client(monkeypatch):
    """Replace GraphClient so a report command runs without Neo4j."""
    import vaultgraph.graph.client as client_mod

    class FakeClient:
        def __init__(self, *_): ...
        def __enter__(self): return self
        def __exit__(self, *_): ...

    monkeypatch.setattr(client_mod, "GraphClient", FakeClient)
