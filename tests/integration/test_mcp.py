"""The MCP server on a throwaway Neo4j, through the SDK's in-process client: the tools it
lists, the same numbers as the API, notes by title, compact results, the errors an agent
can act on, and the read-only client."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from neo4j.exceptions import ClientError

from tests.fakes import fake_embedder, word_count
from tests.integration.test_graph_build import edit, sync, write
from vaultgraph.api.app import create_app
from vaultgraph.config import Neo4jSettings
from vaultgraph.ingestion import embed as embed_runner
from vaultgraph.graph import client as client_mod
from vaultgraph.graph.client import GraphClient, ReadOnly
from vaultgraph.mcp.server import NEO4J_DOWN, NO_INDEX, SHUTDOWN_SECONDS, build_server
from vaultgraph.runtime import Runtime, read_only_client

pytestmark = pytest.mark.integration

DIMS = 32
TWIN_A, TWIN_B = "Evergreen/Twin A.md", "Evergreen/Twin B.md"
TOOLS = {
    "overview", "note_compass", "note_tree", "explain_path", "orphans", "hub_notes",
    "topics", "note_topic", "bridge_notes", "semantic_search", "extraction_coverage",
}


def twin(body: str) -> str:
    lines = "\n".join(f"- {body}" for _ in range(10))
    return f"---\ntags: [evergreen/concept]\n---\n# Notes\n{lines}\n"


@pytest.fixture
def vault(vault_settings):
    """The fixture vault plus two near-identical notes, synced; no vector index yet."""
    root = vault_settings.vault.path
    write(root / TWIN_A, twin("quokka marsupial rottnest island smile"))
    write(root / TWIN_B, twin("quokka marsupial rottnest island smile"))
    sync(vault_settings)
    return vault_settings


@pytest.fixture(autouse=True)
def no_vector_index(db):
    db.execute_query("DROP INDEX chunk_embedding IF EXISTS")


@pytest.fixture
def rt(vault):
    r = Runtime(settings=vault, client=read_only_client(vault), embedder_factory=lambda _: fake_embedder(DIMS))
    yield r
    r.client.close()


@pytest.fixture
def embedded(vault):
    embed_runner.run(vault, fake_embedder(DIMS), word_count)
    return vault


@pytest.fixture
def api(vault):
    app = create_app(vault, embedder_factory=lambda _: fake_embedder(DIMS))
    with TestClient(app, base_url=f"http://127.0.0.1:{vault.api.port}") as c:
        yield lambda route, **params: c.get(f"/api{route}", params=params).json()


def call(rt: Runtime, name: str, **args: Any):
    async def go():
        async with Client(build_server(rt)) as c:
            return await c.call_tool(name, args)

    return asyncio.run(go())


def ok(rt: Runtime, name: str, **args: Any) -> dict[str, Any]:
    r = call(rt, name, **args)
    assert not r.is_error, r.content[0].text
    # The text the model reads is the structured result as compact JSON.
    assert len(r.content) == 1 and "\n" not in r.content[0].text
    assert json.loads(r.content[0].text) == r.structured_content
    return r.structured_content


def error(rt: Runtime, name: str, **args: Any) -> str:
    r = call(rt, name, **args)
    assert r.is_error, r.structured_content
    return r.content[0].text


def test_the_tools_listed(rt):
    async def go():
        async with Client(build_server(rt)) as c:
            return (await c.list_tools()).tools

    tools = asyncio.run(go())
    assert {t.name for t in tools} == TOOLS
    for t in tools:
        assert t.description and len(t.description) > 40, t.name
        assert t.input_schema["type"] == "object" and t.output_schema, t.name
    note_arg = next(t for t in tools if t.name == "note_compass").input_schema["properties"]["note"]
    assert "title" in note_arg["description"]


def test_overview_matches_the_api(rt, embedded, api):
    o = ok(rt, "overview")
    h = api("/graph-health")
    for k in ("notes", "empty_notes", "edges", "unresolved_targets", "by_label", "by_subtype"):
        assert o[k] == h[k], k
    assert o["edges_by_type"] == [{"type": e["type"], "edges": e["edges"]} for e in h["edges_by_type"]]
    assert o["failing_checks"] == [{"title": c["title"], "failing": len(c["rows"])} for c in h["checks"] if not c["passed"]]
    assert "checks" not in o
    assert o["duplicate_titles"] == len(h["duplicate_titles"])
    assert "knowledge" not in o
    health = api("/health")
    assert (o["chunk_index"], o["chunks"]) == (True, health["chunks"])


def test_orphans_page_the_api_list(rt, api):
    full = api("/knowledge/orphans")
    first = ok(rt, "orphans", include_empty=True)
    assert first["total"] == len(full)
    assert len(first["items"]) == min(len(full), rt.settings.mcp.default_limit)
    assert first["has_more"] == (len(full) > rt.settings.mcp.default_limit)
    assert ok(rt, "orphans", include_empty=True, limit=rt.settings.mcp.max_limit)["items"] == full[:rt.settings.mcp.max_limit]
    with_text = ok(rt, "orphans", limit=rt.settings.mcp.max_limit)
    assert with_text["total"] == sum(not r["empty"] for r in full)
    assert not any(r["empty"] for r in with_text["items"])


def test_a_note_by_its_title_without_accents(rt, api):
    c = ok(rt, "note_compass", note="bon mua trong nam")
    assert c["path"] == "Evergreen/Bốn mùa trong năm.md"
    assert c == api("/note/compass", path=c["path"])


def test_the_compass_by_title_matches_the_api(rt, api):
    c = ok(rt, "note_compass", note="crop rotation")
    assert c == api("/note/compass", path="Evergreen/Crop rotation.md")
    # The Synthetic note supports it; the note it supports isn't written yet.
    assert [(r["label"], r["direction"]) for r in c["west"]["rows"]] == [("Supported by", "in")]
    assert "sustainable farming" in [u.lower() for u in c["unresolved"]]
    assert "no note is called" in error(rt, "note_compass", note="no such note anywhere")


def test_the_tree_around_a_note(rt, api):
    h = api("/knowledge/hierarchy/focus", path="Evergreen/Photosynthesis.md", down=2)
    assert ok(rt, "note_tree", note="photosynthesis") == {k: v for k, v in h.items() if k != "selected"}
    assert "no note is called" in error(rt, "note_tree", note="no such note anywhere")


def test_note_tree_lists_every_tree(rt, vault, api):
    # The fixture vault has no tree: a note under two roots.
    root = vault.vault.path
    write(root / "Evergreen/Gốc cây.md", "---\ntags: [evergreen/concept]\n---\n# Notes\n- a root\n")
    write(root / "Evergreen/Other root.md", "---\ntags: [evergreen/concept]\n---\n# Notes\n- another root\n")
    write(root / "Evergreen/Branch.md",
          "---\ntags: [evergreen/concept]\n---\n# Notes\n- (belong-to:: [[Gốc cây]]) and (belong-to:: [[Other root]])\n")
    sync(vault)
    t = ok(rt, "note_tree", note="branch")
    assert sorted(p["root"] for p in t["paths"]) == ["Evergreen/Gốc cây.md", "Evergreen/Other root.md"]
    assert "selected" not in t
    full = api("/knowledge/hierarchy/focus", path="Evergreen/Branch.md", down=2)
    assert t == {k: v for k, v in full.items() if k != "selected"}


def test_explain_path_as_steps(rt, api):
    a, b = "Evergreen/Photosynthesis.md", "Evergreen/Crop rotation.md"
    got = ok(rt, "explain_path", a="photosynthesis", b="crop rotation", hops=12)
    full = api("/path", a=a, b=b, hops=12)
    assert (got["a"], got["b"], got["distance"]) == (a, b, full["distance"])
    assert got["paths"] and len(got["paths"]) <= rt.settings.mcp.max_paths
    assert got["more_paths"] == full["more_paths"] + len(full["paths"]) - len(got["paths"])
    first, want = got["paths"][0]["steps"], full["paths"][0]
    assert [s["from"] for s in first] + [first[-1]["to"]] == [n["path"] for n in want["notes"]]
    # The Synthetic note supports both, and also links Photosynthesis plainly: the typed edge is shown.
    assert [(s["from"], s["relation"], s["forward"]) for s in first] == [
        (a, "support", False), ("Evergreen/Synthetic - Parser edge cases.md", "support", True)]
    assert all("(support:: [[Crop rotation]], [[Photosynthesis]])" in s["evidence"] for s in first)
    assert "same note" in error(rt, "explain_path", a="Photosynthesis", b=a)


def test_search_by_meaning_needs_the_chunk_index(rt):
    assert error(rt, "semantic_search", query="quokka").endswith(NO_INDEX)
    assert error(rt, "extraction_coverage", note="Literature/Fermentation.md").endswith(NO_INDEX)
    assert ok(rt, "overview")["chunk_index"] is False


def test_search_by_meaning(rt, embedded):
    hits = ok(rt, "semantic_search", query="quokka marsupial island")["hits"]
    assert {h["path"] for h in hits[:2]} == {TWIN_A, TWIN_B}
    assert hits[0]["title"] in ("Twin A", "Twin B") and hits[0]["excerpt"].startswith("- quokka")
    # The twins' one chunk is longer than the excerpt: cut at a word, marked.
    assert len(hits[0]["excerpt"]) <= rt.settings.mcp.excerpt_chars + 1 and hits[0]["excerpt"].endswith("…")
    assert hits[0]["cut"] is True


def test_one_kind_of_note_matches_the_api(rt, embedded, api):
    hits = ok(rt, "semantic_search", query="quokka marsupial island", type="Literature", limit=3)["hits"]
    assert len(hits) == 3 and all(h["path"].startswith("Literature/") for h in hits)
    assert [h["path"] for h in hits] == [h["path"] for h in api("/search", q="quokka marsupial island", type="Literature", limit=3)]
    hubs = ok(rt, "hub_notes", type="Literature", limit=3)
    assert hubs == api("/knowledge/hubs", type="Literature", limit=3)
    assert {r["label"] for r in hubs["rows"]} == {"Literature"}
    concepts = api("/knowledge/orphans", type="Evergreen", subtype="concept")
    page = ok(rt, "orphans", type="Evergreen", subtype="concept", include_empty=True, limit=rt.settings.mcp.max_limit)
    assert page["total"] == len(concepts) and page["items"] == concepts[: rt.settings.mcp.max_limit]


def test_a_new_link_shows_without_a_restart(rt, vault):
    def links_out():
        return {n["path"] for n in ok(rt, "note_compass", note="Twin A")["links_out"]}

    assert TWIN_B not in links_out()
    edit(vault.vault.path / TWIN_A, "# Notes\n", "# Notes\n- see [[Twin B]]\n")
    sync(vault)
    assert TWIN_B in links_out()


def test_neo4j_down_is_a_tool_error_and_the_server_keeps_running(vault):
    s = vault.model_copy(update={"neo4j": Neo4jSettings(_env_file=None, uri="bolt://127.0.0.1:1", password="x")})
    rt = Runtime(settings=s, client=read_only_client(s))

    async def go():
        async with Client(build_server(rt)) as c:
            first = await c.call_tool("overview", {})
            second = await c.call_tool("note_compass", {"note": "Photosynthesis"})
            return first, second

    start = time.monotonic()
    first, second = asyncio.run(go())
    assert time.monotonic() - start < 15
    for r in (first, second):
        assert r.is_error and NEO4J_DOWN.format(uri="bolt://127.0.0.1:1") in r.content[0].text
    rt.client.close()


def test_a_read_only_client_cannot_write(neo4j_settings, db, monkeypatch):
    g = GraphClient(neo4j_settings, read_only=True)
    try:
        with pytest.raises(ClientError):
            g.run_cypher("CREATE (:Probe)")
        monkeypatch.setattr(client_mod, "load_query", lambda name: "CREATE (:Probe) RETURN 1 AS x")
        with pytest.raises(ClientError):
            g.run_named("any")
        with pytest.raises(ReadOnly):
            g.write(lambda tx: tx.run("CREATE (:Probe)"))
    finally:
        g.close()
    assert db.execute_query("MATCH (p:Probe) RETURN count(p) AS n").records[0]["n"] == 0


def test_over_http_on_127_0_0_1_only(rt):
    """The app `make serve-mcp` runs: tools through the HTTP client, a foreign Host refused."""
    import socket
    import threading

    import httpx
    import uvicorn

    from vaultgraph.mcp.server import http_config, url

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(http_config(rt, port))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)

        async def go():
            async with Client(url(port)) as c:
                return {t.name for t in (await c.list_tools()).tools}, await c.call_tool("overview", {})

        names, overview = asyncio.run(go())
        assert names == TOOLS and not overview.is_error and overview.structured_content["notes"] > 0
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        body = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        assert httpx.post(url(port), json=body, headers={**headers, "Host": "evil.example:80"}).status_code == 421
        assert httpx.post(url(port), json=body, headers={**headers, "Origin": "http://evil.example"}).status_code == 403

        # A client that stalls mid-request doesn't keep the server from stopping.
        stalled = socket.create_connection(("127.0.0.1", port))
        stalled.sendall(b"POST /mcp HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: 500\r\n\r\n{" % port)
        time.sleep(0.5)
        start = time.monotonic()
        server.should_exit = True
        thread.join(SHUTDOWN_SECONDS + 5)
        assert not thread.is_alive() and time.monotonic() - start < SHUTDOWN_SECONDS + 3
        stalled.close()
    finally:
        server.should_exit = True
        thread.join(5)
