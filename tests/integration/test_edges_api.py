"""/api/edges/all on the fixture vault, which has typed relations and an event's `people`
(specs/05-page-for-edges/spec.md, Tests)."""

from __future__ import annotations

from collections import Counter

import pytest
from fastapi.testclient import TestClient

from vaultgraph.api.app import create_app
from vaultgraph.sync import runner

pytestmark = pytest.mark.integration


@pytest.fixture
def api(vault_settings):
    runner.run(vault_settings)
    with TestClient(create_app(vault_settings), base_url=f"http://127.0.0.1:{vault_settings.api.port}") as c:
        yield c


def get(api, route):
    r = api.get(f"/api{route}")
    assert r.status_code == 200, r.text
    return r.json()


def test_one_row_per_edge_matching_graph_health(api):
    rows = get(api, "/edges/all")
    health = get(api, "/graph-health")
    assert len(rows) == health["edges"]
    assert Counter(r["type"] for r in rows) == {e["type"]: e["edges"] for e in health["edges_by_type"]}


def test_typed_relation_and_its_plain_link(api):
    rows = get(api, "/edges/all")
    rel = next(r for r in rows if r["type"] == "BELONG_TO" and r["source"] == "Evergreen/Synthetic - Parser edge cases.md")
    assert rel["kind"] == "relation" and rel["origin"] == "body"
    assert "belong-to::" in rel["evidence"] and rel["count"] is None and rel["typed_pair"] is None
    link = next(r for r in rows if r["type"] == "LINKS_TO" and (r["source"], r["target"]) == (rel["source"], rel["target"]))
    assert link["kind"] == "link" and link["typed_pair"] is True and link["count"] >= 1
    # A plain link with no typed edge beside it is not typed.
    assert any(r["type"] == "LINKS_TO" and r["typed_pair"] is False for r in rows)


def test_frontmatter_edge_and_its_plain_link(api):
    rows = get(api, "/edges/all")
    people = next(r for r in rows if r["type"] == "INVOLVES")
    assert (people["source"], people["target"]) == ("Reference/2019 - Mở quán cà phê.md", "Reference/Ada Tran.md")
    assert people["kind"] == "frontmatter" and people["origin"] == "frontmatter" and people["field"] == "people"
    assert people["source_label"] == "Reference" and people["source_subtype"] == "event"
    link = next(r for r in rows if r["type"] == "LINKS_TO" and (r["source"], r["target"]) == (people["source"], people["target"]))
    assert link["origin"] == "frontmatter" and link["typed_pair"] is True and link["sections"] == ["frontmatter: people"]
