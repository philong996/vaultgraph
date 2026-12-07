"""Every endpoint on a throwaway Neo4j, through FastAPI's TestClient (specs/04-web-ui/spec.md, Tests)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.fakes import fake_embedder, word_count
from tests.integration.test_reports import write_vault
from vaultgraph.api.app import create_app
from vaultgraph.embed import runner as embed_runner
from vaultgraph.sync import runner as sync_runner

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
    assert h["notes"] == 20 and h["chunks"] > 0 and h["vector_index"] is True
    assert h["last_synced_at"] and h["embedder_loaded"] is False


def test_graph_health(api):
    h = get(api, "/graph-health")
    assert h["notes"] == 20 and h["edges"] == sum(e["edges"] for e in h["edges_by_type"])
    assert [c["passed"] for c in h["checks"]] == [True] * 4
    assert {r["label"] for r in h["by_label"]} == {"Evergreen", "Literature"}


def test_knowledge_summary_matches_the_feature_endpoints(api):
    s = get(api, "/knowledge/summary")
    assert s["most_wanted"] == len(get(api, "/knowledge/most-wanted")) == 1
    orphans = get(api, "/knowledge/orphans")
    assert s["orphans"] == len(orphans) and s["orphans_empty"] == sum(o["empty"] for o in orphans)
    assert s["reading_gap"] == len(get(api, "/knowledge/reading-gap"))
    assert s["open_questions"] == len(get(api, "/knowledge/open-questions")) == 1
    assert s["hierarchy_problems"] == 2  # one cycle, one note with two parents
    assert s["rule_candidates"] == sum(len(r["rows"]) for r in get(api, "/knowledge/rules"))


def test_most_wanted_rows(api):
    [row] = get(api, "/knowledge/most-wanted")
    assert row["target"] == "missing note" and row["notes"] == 2
    assert row["sources"] == ["Evergreen/Answered Q.md", "Evergreen/Open Q.md"]


def test_hubs(api):
    h = get(api, "/knowledge/hubs", limit=3)
    assert h["error"] is None and [r["rank"] for r in h["rows"]] == [1, 2, 3]


def test_hierarchy_whole_and_around_a_note(api):
    h = get(api, "/knowledge/hierarchy")
    assert h["cycles"] == [["Evergreen/Cyc A.md", "Evergreen/Cyc B.md"]]
    assert h["several_parents"] == [{"path": "Evergreen/Two parents.md", "parents": ["Evergreen/Other.md", "Evergreen/Root.md"]}]
    root = next(r for r in h["roots"] if r["path"] == "Evergreen/Root.md")
    mid = next(c for c in root["children"] if c["path"] == "Evergreen/Mid.md")
    assert mid["relation"] == "belong-to"
    assert {(c["path"], c["relation"]) for c in mid["children"]} == {
        ("Evergreen/Leaf.md", "belong-to"), ("Evergreen/Inst.md", "instance-of"),
    }
    around = get(api, "/knowledge/hierarchy", path="Evergreen/Leaf.md")
    assert [r["path"] for r in around["roots"]] == ["Evergreen/Root.md"]
    assert around["cycles"] == []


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
