"""Missing links, similar notes, and the evaluation through the API, on the fixture vault
with FakeBackend vectors and a few notes added to be near-identical."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.fakes import fake_embedder, word_count
from tests.integration.test_graph_build import edit, sync, write
from vaultgraph.api.app import create_app
from vaultgraph.embed import runner as embed_runner
from vaultgraph.graph.client import GraphClient
from vaultgraph.suggestions import missing_links as ml

pytestmark = pytest.mark.integration

DIMS = 32
TWIN_A, TWIN_B = "Evergreen/Twin A.md", "Evergreen/Twin B.md"
PAIR_C, PAIR_D = "Evergreen/Nebula C.md", "Evergreen/Nebula D.md"
ROUTES = ["/note/similar?path=Evergreen/Moon phases.md", "/suggestions/missing-links", "/eval/missing-links",
          f"/suggestions/pair?a={TWIN_A}&b={TWIN_B}"]


def note(body: str, relation: str = "") -> str:
    # Repeated, so the words two notes share outweigh their titles in the bag-of-words vectors.
    lines = "\n".join(f"- {body}" for _ in range(10))
    return f"---\ntags: [evergreen/concept]\n---\n# Notes\n{lines}\n{relation}"


@pytest.fixture(autouse=True)
def no_vector_index(db):
    """Indexes survive `db`'s cleanup: start each test without the vector index."""
    db.execute_query("DROP INDEX chunk_embedding IF EXISTS")


@pytest.fixture
def vault(vault_settings):
    root = vault_settings.vault.path
    write(root / TWIN_A, note("quokka marsupial rottnest island smile"))
    write(root / TWIN_B, note("quokka marsupial rottnest island smile"))
    write(root / PAIR_C, note("nebula stardust cosmic cloud collapse", "- (similar-to:: [[Nebula D]])"))
    write(root / PAIR_D, note("nebula stardust cosmic cloud collapse"))
    sync(vault_settings)
    return vault_settings


def client_for(settings):
    return TestClient(create_app(settings), base_url=f"http://127.0.0.1:{settings.api.port}")


@pytest.fixture
def api(vault):
    embed_runner.run(vault, fake_embedder(DIMS), word_count)
    with client_for(vault) as c:
        yield c


def get(api, route):
    r = api.get(f"/api{route}")
    assert r.status_code == 200, r.text
    return r.json()


def test_every_route_is_409_before_embed(vault):
    with client_for(vault) as c:
        for route in ROUTES:
            r = c.get(f"/api{route}")
            assert r.status_code == 409, route
            assert "vaultgraph embed" in r.json()["detail"]
        assert c.get("/api/knowledge/summary").json()["missing_links"] is None


def test_no_suggested_pair_has_an_edge(api):
    links = get(api, "/suggestions/missing-links")
    assert links
    edges = {frozenset((e["source"], e["target"])) for e in get(api, "/edges/all")}
    assert not [x for x in links if frozenset((x["a"], x["b"])) in edges]
    assert all(x["a"] < x["b"] for x in links)
    assert [x["rank"] for x in links] == list(range(1, len(links) + 1))


def test_near_identical_notes_come_first_as_possible_duplicates(api):
    first = get(api, "/suggestions/missing-links")[0]
    assert (first["a"], first["b"]) == (TWIN_A, TWIN_B)
    assert first["possible_duplicate"] is True
    assert first["a_heading"] == "Notes" and first["b_heading"] == "Notes"
    assert first["a_label"] == "Evergreen" and first["b_subtype"] == "concept"


def test_summary_count_matches_the_list(api):
    assert get(api, "/knowledge/summary")["missing_links"] == len(get(api, "/suggestions/missing-links"))


def test_similar_notes_mark_linked_ones(api):
    rows = get(api, f"/note/similar?path={PAIR_C}")
    assert rows[0]["path"] == PAIR_D and rows[0]["linked"] is True
    twin = get(api, f"/note/similar?path={TWIN_A}&limit=1")
    assert [(r["path"], r["linked"]) for r in twin] == [(TWIN_B, False)]
    assert twin[0]["possible_duplicate"] is True
    # The same threshold as the missing links: a pair flagged in one is flagged in the other.
    listed = {(x["a"], x["b"]): x["possible_duplicate"] for x in get(api, "/suggestions/missing-links")}
    assert listed[(TWIN_A, TWIN_B)] is True


def test_similar_notes_of_an_empty_or_unknown_note(api, db):
    empty = db.execute_query(
        "MATCH (n:Note) WHERE NOT EXISTS { (n)<-[:PART_OF]-() } RETURN n.path AS p LIMIT 1"
    ).records[0]["p"]
    assert get(api, f"/note/similar?path={empty}") == []
    assert api.get("/api/note/similar?path=Evergreen/Nowhere.md").status_code == 404


def test_evaluation_counts_every_typed_relation(api, vault):
    ev = get(api, "/eval/missing-links")
    with GraphClient(vault.neo4j) as g:
        written = g.run_named("suggestions/typed_relations", types=ml.evaluated_types(vault))
        near = ml.neighbours(ml.all_pairs(g, vault).values())
    assert ev["relations"] == len(written) == ev["evaluated"] + ev["not_embedded"]
    assert ev["evaluated"] >= 1 and ev["model"] == "fake:bow"
    assert [r["k"] for r in ev["recall"]] == [5, 10, 20]
    assert "similar-to" in {r["relation"] for r in ev["by_relation"]}
    # The held-out relation between two near-identical notes ranks first.
    assert ml.rank_of(near[PAIR_C], PAIR_D) == 1


def test_a_new_link_drops_the_pair_without_a_restart(api, vault):
    assert (TWIN_A, TWIN_B) in {(x["a"], x["b"]) for x in get(api, "/suggestions/missing-links")}
    edit(vault.vault.path / TWIN_A, "# Notes\n", "# Notes\n- see [[Twin B]]\n")
    sync(vault)
    assert (TWIN_A, TWIN_B) not in {(x["a"], x["b"]) for x in get(api, "/suggestions/missing-links")}


def test_pair_detail_shows_the_chunks_and_the_notes_linked_to_both(api):
    d = get(api, f"/suggestions/pair?a={TWIN_A}&b={TWIN_B}")
    assert (d["a"], d["b"], d["linked"]) == (TWIN_A, TWIN_B, False)
    best = d["chunk_pairs"][0]
    assert "quokka" in best["a"]["text"] and "quokka" in best["b"]["text"]
    assert d["score"] == best["score"] and d["possible_duplicate"] is True
    assert d["paste_into_a"] == "[[Twin B]]" and d["paste_into_b"] == "[[Twin A]]"
    listed = next(x for x in get(api, "/suggestions/missing-links") if (x["a"], x["b"]) == (TWIN_A, TWIN_B))
    assert abs(listed["score"] - d["score"]) < 0.01  # the exact score and the index's agree
    assert [c["score"] for c in d["chunk_pairs"]] == sorted((c["score"] for c in d["chunk_pairs"]), reverse=True)
    assert "near_a" not in d and "near_b" not in d
    assert d["linked_to_both"] == []


def test_linked_to_both_says_which_note_links_to_which(api, vault):
    island = "Evergreen/Island.md"
    write(vault.vault.path / island, note("kangaroo outback desert", "- (belong-to:: [[Twin B]])"))
    edit(vault.vault.path / TWIN_A, "# Notes\n", "# Notes\n- (similar-to:: [[Island]])\n")
    sync(vault)
    both = get(api, f"/suggestions/pair?a={TWIN_A}&b={TWIN_B}")["linked_to_both"]
    assert [n["path"] for n in both] == [island]
    assert [(e["source"], e["type"], e["target"]) for e in both[0]["edges"]] == [
        (TWIN_A, "SIMILAR_TO", island),
        (island, "BELONG_TO", TWIN_B),
    ]
    assert {e["source_label"] for e in both[0]["edges"]} == {"Evergreen"}


def test_pair_detail_of_a_linked_pair_and_of_unknown_notes(api):
    d = get(api, f"/suggestions/pair?a={PAIR_C}&b={PAIR_D}")
    assert d["linked"] is True and d["chunk_pairs"]
    assert api.get(f"/api/suggestions/pair?a={PAIR_C}&b=Evergreen/Nowhere.md").status_code == 404
    assert api.get(f"/api/suggestions/pair?a={PAIR_C}&b={PAIR_C}").status_code == 422
