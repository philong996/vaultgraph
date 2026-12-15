"""Every endpoint on a throwaway Neo4j, through FastAPI's TestClient."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.fakes import fake_embedder, word_count
from tests.integration.test_reports import write_vault
from vaultgraph.api.app import create_app
from vaultgraph.ingestion import embed as embed_runner
from vaultgraph.ingestion import sync as sync_runner

pytestmark = pytest.mark.integration

DIMS = 32


@pytest.fixture
def api(vault_settings, tmp_path, db):
    """The small knowledge vault plus a Vietnamese note, synced and embedded with the FakeBackend."""
    db.execute_query("DROP INDEX chunk_embedding IF EXISTS")
    vault = tmp_path / "small"
    write_vault(vault)
    (vault / "Evergreen/Cà phê sữa đá.md").write_text(
        "---\ntags: [evergreen/concept]\n---\n# Notes\n- Brewed slowly with a phin filter, then poured over ice.\n- Uống chậm, thêm đá.\n",
        encoding="utf-8",
    )
    s = vault_settings.model_copy(update={"vault": vault_settings.vault.model_copy(update={"path": vault})})
    sync_runner.run(s)
    embed_runner.run(s, fake_embedder(DIMS), word_count)
    app = create_app(s, embedder_factory=lambda _: fake_embedder(DIMS))
    with TestClient(app, base_url=f"http://127.0.0.1:{s.api.port}") as c:
        yield c


def get(api, route, **params):
    r = api.get(f"/api{route}", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_health(api):
    h = get(api, "/health")
    assert h["neo4j"] and h["vault_name"] == "small"
    assert h["notes"] == 21 and h["chunks"] > 0 and h["vector_index"] is True
    assert h["last_synced_at"] and h["embedder_loaded"] is False


def test_graph_health(api):
    h = get(api, "/graph-health")
    assert h["notes"] == 21 and h["edges"] == sum(e["edges"] for e in h["edges_by_type"])
    assert [c["passed"] for c in h["checks"]] == [True] * 4
    assert {r["label"] for r in h["by_label"]} == {"Evergreen", "Literature"}


def test_there_is_no_knowledge_summary(api):
    assert api.get("/api/knowledge/summary").status_code == 404


def test_most_wanted_rows(api):
    [row] = get(api, "/knowledge/most-wanted")
    assert row["target"] == "missing note" and row["notes"] == 2
    assert row["sources"] == ["Evergreen/Answered Q.md", "Evergreen/Open Q.md"]


def test_hubs(api):
    h = get(api, "/knowledge/hubs", limit=3)
    assert h["error"] is None and [r["rank"] for r in h["rows"]] == [1, 2, 3]


def test_hierarchy_index(api):
    h = get(api, "/knowledge/hierarchy")
    assert h["cycles"] == [["Evergreen/Cyc A.md", "Evergreen/Cyc B.md"]]
    assert "several_parents" not in h
    assert [(t["root"], t["size"], t["depth"]) for t in h["trees"]] == [("Evergreen/Root.md", 4, 2), ("Evergreen/Other.md", 2, 1)]
    assert all(t["changed"] for t in h["trees"])


def test_hierarchy_focus(api):
    two = get(api, "/knowledge/hierarchy/focus", path="Evergreen/Two parents.md")
    assert [(x["root"], x["level"], x["tree_depth"], x["tree_size"]) for x in two["paths"]] == [
        ("Evergreen/Root.md", 1, 2, 4), ("Evergreen/Other.md", 1, 1, 2),
    ]
    assert two["selected"] == 0
    assert get(api, "/knowledge/hierarchy/focus", path="Evergreen/Two parents.md", root="Evergreen/Other.md")["selected"] == 1
    assert [s["path"] for s in two["paths"][1]["siblings"]] == ["Evergreen/Part.md"]
    root = get(api, "/knowledge/hierarchy/focus", path="Evergreen/Root.md", down=1)
    assert [(b["path"], b["truncated"]) for b in root["below"]] == [("Evergreen/Mid.md", True), ("Evergreen/Two parents.md", False)]
    assert root["size"] == 4 and root["relations_below"] == {"belong-to": 3, "instance-of": 1}
    cyc = get(api, "/knowledge/hierarchy/focus", path="Evergreen/Cyc A.md")
    assert cyc["paths"] == [] and cyc["selected"] is None and cyc["cycles"] == [["Evergreen/Cyc A.md", "Evergreen/Cyc B.md"]]
    assert api.get("/api/knowledge/hierarchy/focus", params={"path": "Evergreen/Nope.md"}).status_code == 404


def test_hierarchy_search(api):
    hits = get(api, "/knowledge/hierarchy/search", q="two")
    assert [(h["path"], h["trees"], h["root"], h["level"]) for h in hits] == [("Evergreen/Two parents.md", 2, "Evergreen/Root.md", 1)]
    roots = {h["path"]: h for h in get(api, "/knowledge/hierarchy/search", q="root")}
    assert roots["Evergreen/Root.md"]["is_root"] and roots["Evergreen/Root.md"]["size"] == 4


def test_rules(api):
    rules = {r["rule"]: r for r in get(api, "/knowledge/rules")}
    assert set(rules) == {"instance_belong", "belong_chain", "lead_chain"}
    assert {(r["a"], r["suggest"]) for r in rules["lead_chain"]["rows"]} == {
        ("Evergreen/Cause.md", "(lead-to:: [[Final]])"),
    }


def test_note_edges_by_type(api):
    n = get(api, "/note", path="Evergreen/Mid.md")
    assert n["title"] == "Mid" and n["label"] == "Evergreen" and n["subtype"] == "concept"
    assert [g["type"] for g in n["out_edges"]] == ["BELONG_TO", "LINKS_TO"]
    assert [g["type"] for g in n["in_edges"]] == ["BELONG_TO", "INSTANCE_OF", "LINKS_TO"]
    links_in = next(g for g in n["in_edges"] if g["type"] == "LINKS_TO")
    assert {x["path"] for x in links_in["notes"]} == {"Evergreen/Leaf.md", "Evergreen/Inst.md"}
    assert all(x["count"] == 1 for x in links_in["notes"])
    assert n["chunks"] == 1 and "body_hash" not in n["properties"]


def test_the_compass_of_a_note(api):
    c = get(api, "/note/compass", path="Evergreen/Mid.md")
    assert (c["title"], c["label"], c["subtype"]) == ("Mid", "Evergreen", "concept")

    def rows(side):
        return [(r["label"], r["direction"], [(n["title"], n["subtype"]) for n in r["notes"]]) for r in c[side]["rows"]]

    assert rows("north") == [("Belongs to", "out", [("Root", "concept")])]
    assert rows("south") == [("Members", "in", [("Leaf", "concept")]), ("Examples", "in", [("Inst", "concept")])]
    assert c["west"]["rows"] == [] and c["west"]["questions"]
    # Every link to or from Mid comes with a typed relation, so no plain link is left.
    assert c["links_out"] == [] and c["links_in"] == []
    other = get(api, "/note/compass", path="Evergreen/Other.md")
    assert [(r["label"], [n["title"] for n in r["notes"]]) for r in other["south"]["rows"]] == [
        ("Members", ["Two parents"]), ("Parts", ["Part"]),
    ]
    assert api.get("/api/note/compass", params={"path": "Evergreen/Nope.md"}).status_code == 404


def test_note_properties_of_literature(api):
    n = get(api, "/note", path="Literature/Read.md")
    assert n["label"] == "Literature" and "title_key" not in n["properties"]


def test_note_list_counts_and_matches_graph_health(api):
    rows = get(api, "/notes/all")
    health = get(api, "/graph-health")
    assert len(rows) == health["notes"] and sum(r["empty"] for r in rows) == health["empty_notes"]
    by_label = {r["label"]: r["notes"] for r in health["by_label"]}
    assert {lbl: sum(r["label"] == lbl for r in rows) for lbl in by_label} == by_label
    mid = next(r for r in rows if r["path"] == "Evergreen/Mid.md")
    # Leaf and Inst link to Mid with a typed relation and a LINKS_TO each: counted once per note.
    assert mid["links_in"] == 2 and mid["links_out"] == 1
    assert mid["typed"] == 3 and mid["chunks"] == 1
    # The notes with no link either way are the orphans.
    unlinked = {r["path"] for r in rows if r["links_in"] + r["links_out"] == 0}
    assert unlinked == {r["path"] for r in get(api, "/knowledge/orphans")}


def test_unknown_note_is_404(api):
    for path in ("/note", "/neighbourhood"):
        r = api.get(f"/api{path}", params={"path": "Evergreen/Nope.md"})
        assert r.status_code == 404 and "Evergreen/Nope.md" in r.json()["detail"]


def test_neighbourhood_one_and_two_hops(api):
    one = get(api, "/neighbourhood", path="Evergreen/Leaf.md")
    assert {(n["path"], n["ring"]) for n in one["nodes"]} == {("Evergreen/Leaf.md", 0), ("Evergreen/Mid.md", 1)}
    assert {(e["source"], e["type"], e["target"]) for e in one["edges"]} == {
        ("Evergreen/Leaf.md", "BELONG_TO", "Evergreen/Mid.md"), ("Evergreen/Leaf.md", "LINKS_TO", "Evergreen/Mid.md"),
    }
    two = get(api, "/neighbourhood", path="Evergreen/Leaf.md", hops=2)
    rings = {n["path"]: n["ring"] for n in two["nodes"]}
    assert rings["Evergreen/Root.md"] == 2 and rings["Evergreen/Inst.md"] == 2
    assert not two["truncated"]
    # Edges between two notes of the last ring are drawn too.
    assert ("Evergreen/Mid.md", "BELONG_TO", "Evergreen/Root.md") in {(e["source"], e["type"], e["target"]) for e in two["edges"]}


def test_neighbourhood_limit_truncates(api):
    n = get(api, "/neighbourhood", path="Evergreen/Root.md", hops=2, limit=10)
    assert len(n["nodes"]) <= 10


def test_find_notes_ignores_case_and_accents_form(api):
    hits = get(api, "/notes", q="CÀ PHÊ")
    assert [h["path"] for h in hits] == ["Evergreen/Cà phê sữa đá.md"]
    # Without accents, and with the words in another order.
    for q in ("ca phe", "da sua", "đá CA"):
        assert [h["path"] for h in get(api, "/notes", q=q)] == ["Evergreen/Cà phê sữa đá.md"], q
    assert get(api, "/notes", q="ca phe tea") == []  # every word is needed
    starts = get(api, "/notes", q="cyc")
    assert [h["title"] for h in starts] == ["Cyc A", "Cyc B"]


def test_search_by_words(api):
    hits = get(api, "/search", q="phin filter", mode="text")
    assert hits[0]["path"] == "Evergreen/Cà phê sữa đá.md"
    # Words in any order, apart from each other, with or without accents.
    for q in ("filter brewed", "uong cham da", "thêm uống"):
        assert [h["path"] for h in get(api, "/search", q=q, mode="text")] == ["Evergreen/Cà phê sữa đá.md"], q
    assert get(api, "/search", q="phin espresso", mode="text") == []  # every word is needed
    # Lucene syntax is searched as words, never an error (get() asserts the 200),
    # and "AND" is the word "and", not an operator.
    get(api, "/search", q="C++ (book) AND", mode="text")
    hits = get(api, "/search", q="AND", mode="text")
    assert hits and all(" and " in h["text"] for h in hits)


def test_search_by_meaning_loads_the_embedder_once(api):
    hits = get(api, "/search", q="poured over ice phin")
    assert hits[0]["path"] == "Evergreen/Cà phê sữa đá.md"
    assert get(api, "/health")["embedder_loaded"] is True


def test_search_and_lists_keep_one_kind_of_note(api):
    literature = {"Literature/Read.md", "Literature/Unread.md"}  # the Literature notes with text
    # By meaning: the filter fills the page with the notes the index's top chunks would miss,
    # each scored as it is without the filter.
    query = "poured over ice phin"
    unfiltered = {h["path"]: h["score"] for h in get(api, "/search", q=query, limit=50)}
    hits = get(api, "/search", q=query, type="Literature", limit=2)
    assert {h["path"] for h in hits} == literature
    assert all(abs(h["score"] - unfiltered[h["path"]]) < 1e-6 for h in hits)
    assert get(api, "/search", q=query, type="Literature", subtype="book") == []
    # By words.
    assert {h["path"] for h in get(api, "/search", q="notes", mode="text", type="Literature")} == literature
    assert get(api, "/search", q="phin", mode="text", type="Literature") == []

    rows = get(api, "/knowledge/hubs", type="Literature", limit=200)["rows"]
    assert {r["label"] for r in rows} == {"Literature"} and len(rows) == 3
    vault_rank = {r["path"]: r["rank"] for r in get(api, "/knowledge/hubs", limit=200)["rows"]}
    assert [r["rank"] for r in rows] == [vault_rank[r["path"]] for r in rows]

    assert {r["path"] for r in get(api, "/knowledge/orphans", type="Evergreen", subtype="CONCEPT")} \
        == {"Evergreen/Lonely.md", "Evergreen/Empty lonely.md", "Evergreen/Cà phê sữa đá.md"}
    assert api.get("/api/knowledge/orphans", params={"type": "Note"}).status_code == 422


def test_topic_clusters(api):
    r = get(api, "/knowledge/topic-clusters")
    assert r["error"] is None
    assert r["in_topics"] + r["in_small_groups"] + r["no_links"] == 21
    assert r["no_links"] == len(get(api, "/knowledge/orphans"))
    assert sum(t["size"] for t in r["topics"]) == r["in_topics"]
