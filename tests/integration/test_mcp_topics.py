"""The MCP server's topic tools on a throwaway Neo4j with GDS: the same topics, places, and
bridge notes as the API, on the vault of `test_topic_clusters`."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.integration.test_mcp import error, ok
from tests.integration.test_topic_clusters import NOTES, synced, write  # noqa: F401 (synced is a fixture)
from vaultgraph.api.app import create_app
from vaultgraph.features import topic_clusters
from vaultgraph.features.common import GDS_MISSING
from vaultgraph.ingestion import sync as runner
from vaultgraph.runtime import Runtime, read_only_client

pytestmark = pytest.mark.integration


@pytest.fixture
def rt(synced):  # noqa: F811
    r = Runtime(settings=synced, client=read_only_client(synced))
    yield r
    r.client.close()


@pytest.fixture
def api(synced):  # noqa: F811
    with TestClient(create_app(synced), base_url=f"http://127.0.0.1:{synced.api.port}") as c:
        yield lambda route, **params: c.get(f"/api{route}", params=params).json()


def test_topics_match_the_api(rt, api):
    got, clusters, found = ok(rt, "topics"), api("/knowledge/topic-clusters"), api("/knowledge/topic-map")
    assert got["notes"] == {k: clusters[k] for k in ("in_topics", "in_small_groups", "no_links")}
    assert sum(got["notes"].values()) == len(NOTES) == ok(rt, "overview")["notes"]
    same = ("key", "label", "size", "by_label", "links_inside", "links_outside")
    assert [{k: t[k] for k in same} for t in got["topics"]] == [{k: t[k] for k in same} for t in clusters["topics"]]
    assert [t["subtopics"] for t in got["topics"]] == [len(t["subtopics"]) for t in clusters["topics"]]
    assert [t["linked_topics"] for t in got["topics"]] == [
        sum(t["key"] in (e["a"], e["b"]) for e in found["edges"]) for t in clusters["topics"]] == [1, 1]


def test_every_notes_topic_matches_the_api(rt, api):
    clusters, bridges = api("/knowledge/topic-clusters"), {r["path"]: r for r in api("/knowledge/bridge-notes")["rows"]}
    rows = {t["key"]: t for t in ok(rt, "topics")["topics"]}
    holds = {n["path"]: t["key"] for t in clusters["topics"] for n in t["notes"]}
    assert bridges and len(holds) < len(NOTES)
    for path in NOTES:
        got = ok(rt, "note_topic", note=path)
        if path not in holds:
            assert got == {"note": path, "topic": None, "subtopic": None, "links_inside": None, "links_outside": None, "bridge": None}
            continue
        linked, row = api("/note/linked", path=path)["topic"], bridges.get(path)
        assert got["topic"] == rows[holds[path]]
        assert (got["links_inside"], got["links_outside"]) == (linked["links_inside"], linked["links_outside"])
        assert (got["bridge"] is None) == (row is None)
        if row:
            assert {k: got["bridge"][k] for k in ("rank", "kind", "paths", "spread")} == {k: row[k] for k in ("rank", "kind", "paths", "spread")}
            assert got["bridge"]["connects"] == [{"topic": c["topic"], "notes": [n["path"] for n in c["notes"]]} for c in row["connects"]]


def test_bridge_notes_match_the_api(rt, api):
    full = api("/knowledge/bridge-notes")
    got = ok(rt, "bridge_notes")
    assert [(r["path"], r["rank"], r["kind"]) for r in got["items"]] == [(r["path"], r["rank"], r["kind"]) for r in full["rows"]]
    assert (got["total"], got["cutoffs"], got["ranked"]) == (len(full["rows"]), full["cutoffs"], full["ranked"])
    first = ok(rt, "bridge_notes", limit=1)
    assert first["has_more"] and first["items"] == got["items"][:1]
    assert ok(rt, "bridge_notes", limit=1, offset=1)["items"] == got["items"][1:2]
    key = got["items"][0]["topic"]["key"]
    want = [r for r in got["items"] if r["topic"]["key"] == key]
    # The key, the topic's name, and any note in it name the same topic.
    for topic in (key, got["items"][0]["topic"]["label"].lower(), got["items"][0]["path"]):
        page = ok(rt, "bridge_notes", topic=topic)
        assert (page["items"], page["total"]) == (want, len(want))
    assert ok(rt, "bridge_notes", type="Literature")["total"] == 0
    kind = got["items"][0]["kind"]
    assert ok(rt, "bridge_notes", kind=kind)["items"] == [r for r in got["items"] if r["kind"] == kind]
    assert "is in no topic" in error(rt, "bridge_notes", topic="Alone")
    assert "no note is called" in error(rt, "bridge_notes", topic="no such note anywhere")


def test_a_new_link_moves_a_note_without_a_restart(rt, synced):  # noqa: F811
    assert ok(rt, "note_topic", note="Alone")["topic"] is None
    write(synced.vault.path, {"Evergreen/Alone.md": ("concept", "[[Tea]] [[Pot]] [[Leaf]]")})
    runner.run(synced)
    assert "Tea" in ok(rt, "note_compass", note="Alone")["links_out"][-1]["title"]
    assert ok(rt, "note_topic", note="Alone")["links_inside"] == 3


def test_no_gds_is_a_tool_error(rt, monkeypatch):
    monkeypatch.setattr(topic_clusters, "gds_available", lambda client: False)
    for name, args in (("topics", {}), ("note_topic", {"note": "Tea"}), ("bridge_notes", {})):
        assert f"{GDS_MISSING}: start Neo4j with the GDS plugin" in error(rt, name, **args)
