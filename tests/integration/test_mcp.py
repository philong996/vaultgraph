"""The MCP server on a throwaway Neo4j, through the SDK's in-process client: the tools it
lists, the same numbers as the API, notes by title, the errors an agent can act on, and
the read-only client."""

from __future__ import annotations

import asyncio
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
    "overview", "note_edges", "note_compass", "neighbourhood", "list_edges",
    "most_wanted", "orphans", "reading_gap", "open_questions", "hub_notes", "hierarchy", "rule_candidates",
    "search", "similar_notes", "extraction_coverage", "suggest_links", "compare_notes", "explain_path",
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
    note_arg = next(t for t in tools if t.name == "note_edges").input_schema["properties"]["note"]
    assert "title" in note_arg["description"]


def test_overview_matches_the_api(rt, embedded, api):
    o = ok(rt, "overview")
    h = api("/graph-health")
    for k in ("notes", "empty_notes", "edges", "unresolved_targets", "by_label", "by_subtype", "edges_by_type"):
        assert o[k] == h[k], k
    assert [(c["name"], c["passed"], c["failing"]) for c in o["checks"]] == [
        (c["name"], c["passed"], len(c["rows"])) for c in h["checks"]]
    assert o["duplicate_titles"] == len(h["duplicate_titles"])
    assert "knowledge" not in o
    health = api("/health")
    assert (o["chunk_index"], o["chunks"]) == (True, health["chunks"])


@pytest.mark.parametrize(("tool", "route"), [
    ("most_wanted", "/knowledge/most-wanted"), ("orphans", "/knowledge/orphans"),
    ("reading_gap", "/knowledge/reading-gap"), ("open_questions", "/knowledge/open-questions"),
    ("list_edges", "/edges/all"),
])
def test_list_tools_page_the_api_lists(rt, api, tool, route):
    full = api(route)
    first = ok(rt, tool)
    assert first["total"] == len(full)
    assert len(first["items"]) == min(len(full), rt.settings.mcp.default_limit)
    assert first["has_more"] == (len(full) > rt.settings.mcp.default_limit)
    every = ok(rt, tool, limit=rt.settings.mcp.max_limit)["items"]
    key = "target" if tool == "most_wanted" else None
    if key:
        assert [r[key] for r in every] == [r[key] for r in full[:len(every)]]
    elif tool != "list_edges":
        assert every == full[:len(every)]


def test_most_wanted_lists_a_few_sources_and_the_whole_count(rt, api):
    rows = ok(rt, "most_wanted", limit=100)["items"]
    full = {r["target"]: r for r in api("/knowledge/most-wanted")}
    for r in rows:
        assert r["notes"] == full[r["target"]]["notes"]
        assert r["sources"] == full[r["target"]]["sources"][:rt.settings.mcp.sources_per_row]


def test_a_note_by_its_title_without_accents(rt, api):
    e = ok(rt, "note_edges", note="bon mua trong nam")
    assert e["path"] == "Evergreen/Bốn mùa trong năm.md"
    n = api("/note", path=e["path"])
    for k in ("out_edges", "in_edges", "unresolved_targets", "chunks"):
        assert e[k] == n[k], k
    assert "properties" not in e and "tags" not in e
    assert "no note is called" in error(rt, "note_edges", note="no such note anywhere")


def test_the_compass_by_title_matches_the_api(rt, api):
    c = ok(rt, "note_compass", note="crop rotation")
    assert c == api("/note/compass", path="Evergreen/Crop rotation.md")
    # The Synthetic note supports it; the note it supports isn't written yet.
    assert [(r["label"], r["direction"]) for r in c["west"]["rows"]] == [("Supported by", "in")]
    assert "sustainable farming" in [u.lower() for u in c["unresolved"]]
    assert "no note is called" in error(rt, "note_compass", note="no such note anywhere")


def test_filters_and_the_hierarchy_around_a_note(rt, api):
    path = "Evergreen/Photosynthesis.md"
    edges = ok(rt, "list_edges", note="photosynthesis", limit=100)
    assert edges["items"] and all(path in (r["source"], r["target"]) for r in edges["items"])
    links = ok(rt, "list_edges", relation="links-to", limit=1)
    assert links["total"] == sum(r["type"] == "LINKS_TO" for r in api("/edges/all"))
    h = api("/knowledge/hierarchy/focus", path=path, down=2)
    assert ok(rt, "hierarchy", note="photosynthesis") == h
    assert "no note is called" in error(rt, "hierarchy", note="no such note anywhere")


def test_explain_path_matches_the_api(rt, api):
    a, b = "Evergreen/Photosynthesis.md", "Evergreen/Solar System.md"
    assert ok(rt, "explain_path", a="photosynthesis", b="solar system", hops=12) == api("/path", a=a, b=b, hops=12)
    assert "same note" in error(rt, "explain_path", a="Photosynthesis", b=a)


def test_search_and_suggestions_need_the_chunk_index(rt):
    assert error(rt, "search", query="quokka").endswith(NO_INDEX)
    assert error(rt, "similar_notes", note="Twin A").endswith(NO_INDEX)
    assert error(rt, "suggest_links").endswith(NO_INDEX)
    assert error(rt, "compare_notes", a="Twin A", b="Twin B").endswith(NO_INDEX)
    assert ok(rt, "overview")["chunk_index"] is False


def test_search_by_meaning(rt, embedded):
    hits = ok(rt, "search", query="quokka marsupial island")["hits"]
    assert {h["path"] for h in hits[:2]} == {TWIN_A, TWIN_B}
    assert hits[0]["title"] in ("Twin A", "Twin B") and hits[0]["excerpt"].startswith("- quokka")
    # The twins' one chunk is longer than the excerpt: cut at a word, marked.
    assert len(hits[0]["excerpt"]) <= rt.settings.mcp.excerpt_chars + 1 and hits[0]["excerpt"].endswith("…")
    assert hits[0]["cut"] is True


def test_suggestions_and_their_reasons(rt, embedded, api):
    similar = ok(rt, "similar_notes", note="twin a")
    assert similar["note"]["path"] == TWIN_A and similar["notes"][0]["path"] == TWIN_B
    pairs = ok(rt, "suggest_links", note="Twin A", include_duplicates=True)["items"]
    assert (pairs[0]["a"], pairs[0]["b"], pairs[0]["possible_duplicate"]) == (TWIN_A, TWIN_B, True)
    assert all(not p["possible_duplicate"] for p in ok(rt, "suggest_links", limit=100)["items"])
    c = ok(rt, "compare_notes", a="Twin A", b="Twin B", limit=1)
    full = api("/suggestions/pair", a=TWIN_A, b=TWIN_B)
    assert len(c["chunk_pairs"]) == 1 and c["chunk_pairs_total"] == len(full["chunk_pairs"])
    assert c["score"] == full["score"] and c["linked_to_both"] == full["linked_to_both"]


def test_a_new_link_drops_the_pair_without_a_restart(rt, embedded):
    def pairs():
        return {(p["a"], p["b"]) for p in ok(rt, "suggest_links", include_duplicates=True, limit=100)["items"]}

    assert (TWIN_A, TWIN_B) in pairs()
    edit(embedded.vault.path / TWIN_A, "# Notes\n", "# Notes\n- see [[Twin B]]\n")
    sync(embedded)
    assert (TWIN_A, TWIN_B) not in pairs()


def test_neo4j_down_is_a_tool_error_and_the_server_keeps_running(vault):
    s = vault.model_copy(update={"neo4j": Neo4jSettings(_env_file=None, uri="bolt://127.0.0.1:1", password="x")})
    rt = Runtime(settings=s, client=read_only_client(s))

    async def go():
        async with Client(build_server(rt)) as c:
            first = await c.call_tool("overview", {})
            second = await c.call_tool("note_edges", {"note": "Photosynthesis"})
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
