"""Topic clusters, the topic map, and bridge notes on a throwaway Neo4j with GDS: two linked groups joined by one link."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from neo4j.exceptions import ClientError

from vaultgraph.api.app import create_app
from vaultgraph.config import TopicLayer
from vaultgraph.features import orphans, topic_clusters as feature
from vaultgraph.features.bridge_notes import cached_bridge_notes, paths_share
from vaultgraph.features.topic_clusters import cached_topic_clusters, links_graph, topic_clusters
from vaultgraph.graph.client import GraphClient, load_query
from vaultgraph.ingestion import sync as runner
from vaultgraph.runtime import Runtime
from vaultgraph.text import relation_type

pytestmark = pytest.mark.integration

NOTES = {
    "Evergreen/Tea.md": ("concept", "[[Pot]] [[Leaf]] [[Water]]"),
    "Evergreen/Pot.md": ("concept", "(belong-to:: [[Tea]]) (support:: [[Tea]]) [[Leaf]]"),
    "Evergreen/Leaf.md": ("concept", "[[Water]]"),
    "Evergreen/Water.md": ("concept", "[[Pot]]"),
    "Evergreen/Star.md": ("concept", "[[Planet]] [[Moon]] [[Orbit]]"),
    "Evergreen/Planet.md": ("concept", "[[Moon]] [[Orbit]]"),
    "Evergreen/Moon.md": ("concept", "[[Orbit]]"),
    "Evergreen/Orbit.md": ("concept", "[[Water]]"),  # the one link between the groups
    "Literature/Sky book.md": ("book", "[[Star]] [[Planet]] [[Sky chapter]]"),
    "Literature/Sky chapter.md": ("book-chapter", "only the book links here"),
    "Reference/Ann.md": ("person", "a person"),
    "Literature/Article.md": ("article", "words", "author: '[[Ann]]'\n"),
    "Evergreen/Alone.md": ("concept", "no links"),
}


def write(vault, notes) -> None:
    for rel, (subtype, body, *front) in notes.items():
        entity = rel.split("/", 1)[0].lower()
        heading = "Summary" if entity == "literature" else "Notes"
        p = vault / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"---\ntags: [{entity}/{subtype}]\n{''.join(front)}---\n# {heading}\n- {body}\n", encoding="utf-8")


@pytest.fixture
def synced(vault_settings, tmp_path):
    vault = tmp_path / "topics"
    write(vault, NOTES)
    s = vault_settings.model_copy(update={
        "vault": vault_settings.vault.model_copy(update={"path": vault}),
        "topics": vault_settings.topics.model_copy(update={"min_size": 3}),
    })
    runner.run(s)
    return s


def with_layers(settings, layers):
    return settings.model_copy(update={"topics": settings.topics.model_copy(update={"layers": list(layers)})})


def gds_graphs(db) -> int:
    return db.execute_query("CALL gds.graph.list() YIELD graphName RETURN count(*) AS c").records[0]["c"]


def test_two_groups_are_two_topics(synced, db):
    with GraphClient(synced.neo4j, read_only=True) as g:
        r = topic_clusters(g, synced)
        alone = orphans.orphans(g)
    assert r.error is None
    # The chapter only the book links to is in the book's topic.
    assert [sorted(n.title for n in t.notes) for t in r.topics] == [
        ["Moon", "Orbit", "Planet", "Sky book", "Sky chapter", "Star"], ["Leaf", "Pot", "Tea", "Water"],
    ]
    assert [t.label for t in r.topics] == ["Planet", "Leaf"]
    assert [t.links_outside for t in r.topics] == [1, 1]
    assert (r.in_topics, r.in_small_groups, r.small_groups, r.no_links) == (10, 2, 1, 1)
    assert r.no_links == len(alone) and r.in_topics + r.in_small_groups + r.no_links == len(NOTES)
    assert gds_graphs(db) == 0


def test_separate_runs_give_the_same_topics(synced):
    def run():
        with GraphClient(synced.neo4j) as g:
            return topic_clusters(g, synced)

    assert run() == run()


def test_a_pair_counts_once_and_a_typed_relation_weighs_more(synced, db):
    with GraphClient(synced.neo4j) as g:
        g.run_cypher(load_query("topic_clusters/project"), graph="test-weights", typed_weight=3.0,
                     typed=[relation_type(r) for r in synced.relations.vocabulary], paths=None)
        try:
            rows = db.execute_query(
                "CALL gds.graph.relationshipProperty.stream('test-weights', 'weight') "
                "YIELD sourceNodeId AS s, targetNodeId AS t, propertyValue AS w "
                "RETURN gds.util.asNode(s).title AS a, gds.util.asNode(t).title AS b, w"
            ).records
        finally:
            g.run_cypher(load_query("gds/drop"), graph="test-weights")
    weights = {}
    for r in rows:
        weights.setdefault((r["a"], r["b"]), []).append(r["w"])
    assert weights["Pot", "Tea"] == weights["Tea", "Pot"] == [3.0]  # two typed relations and links both ways
    assert weights["Article", "Ann"] == [1.0]  # a frontmatter edge
    assert weights["Leaf", "Water"] == [1.0]


def test_a_failed_run_still_drops_the_gds_graph(synced, db):
    bad = TopicLayer.model_construct(gamma="not a number", split_above=3)
    for layers in ([bad], [TopicLayer(gamma=1.0), bad]):
        with GraphClient(synced.neo4j) as g, pytest.raises(ClientError):
            topic_clusters(g, with_layers(synced, layers))
        assert gds_graphs(db) == 0


def test_a_topic_splits_into_subtopics_inside_it(synced, db):
    # A low first gamma joins the two linked groups into one topic; the next layers take them apart.
    one = TopicLayer(gamma=0.01)
    split, again = TopicLayer(gamma=1.0, split_above=9), TopicLayer(gamma=3.0, split_above=5)

    def run(*layers):
        with GraphClient(synced.neo4j, read_only=True) as g:
            return topic_clusters(g, with_layers(synced, layers))

    [whole] = run(one).topics
    assert whole.size == 10 and whole.subtopics == []
    [topic] = run(one, split).topics
    assert topic.model_copy(update={"subtopics": [], "no_subtopic": 0}) == whole
    assert [sorted(n.title for n in t.notes) for t in topic.subtopics] == [
        ["Moon", "Orbit", "Planet", "Sky book", "Sky chapter", "Star"], ["Leaf", "Pot", "Tea", "Water"],
    ]
    assert run(one, split) == run(one, split)

    def check(t):
        for s in t.subtopics:
            assert {n.path for n in s.notes} <= {n.path for n in t.notes}
            check(s)
        if t.subtopics:
            assert sum(s.size for s in t.subtopics) + t.no_subtopic == t.size

    for t in run(one, split, again).topics:
        check(t)
    assert gds_graphs(db) == 0


def test_an_empty_graph_has_no_topics(synced, db):
    db.execute_query("MATCH (n) DETACH DELETE n")
    with GraphClient(synced.neo4j) as g:
        r = topic_clusters(g, synced)
    assert r.error is None and r.topics == [] and r.no_links == 0


def test_the_cache_is_renewed_after_a_sync(synced):
    with GraphClient(synced.neo4j) as g:
        rt = Runtime(settings=synced, client=g)
        before = cached_topic_clusters(rt)
        assert cached_topic_clusters(rt) is before
        write(synced.vault.path, {"Evergreen/Cup.md": ("concept", "[[Tea]] [[Pot]]")})
        runner.run(synced)
        after = cached_topic_clusters(rt)
    assert after.in_topics == before.in_topics + 1


def test_a_broad_note_names_its_topic(synced):
    # Leaf has the most links in its topic. Two notes below Tea, one of them two steps down, are half of it.
    write(synced.vault.path, {"Evergreen/Leaf.md": ("concept", "(belong-to:: [[Pot]]) [[Water]]")})
    runner.run(synced)
    with TestClient(create_app(synced), base_url=f"http://127.0.0.1:{synced.api.port}") as c:
        [_, t] = c.get("/api/knowledge/topic-clusters").json()["topics"]
    assert (t["label"], t["size"], t["key"]) == ("Tea", 4, "Evergreen/Tea.md")
    assert t["naming"] == {
        "rule": "hierarchy", "links": 3, "min_share": 0.3,
        "broadest": {"path": "Evergreen/Tea.md", "title": "Tea", "below": 2},
    }


# --- Topic map --------------------------------------------------------------------


@pytest.fixture
def api(synced):
    # Tea's group also holds a note with an accented path, typed to a note of the other group.
    write(synced.vault.path, {"Evergreen/Trà đá.md": ("concept", "(support:: [[Tea]]) (support:: [[Pot]]) [[Leaf]] (support:: [[Star]])")})
    runner.run(synced)
    with TestClient(create_app(synced), base_url=f"http://127.0.0.1:{synced.api.port}") as c:
        yield c


def test_the_map_joins_the_two_topics(api):
    m = api.get("/api/knowledge/topic-map").json()
    clusters = api.get("/api/knowledge/topic-clusters").json()
    assert [(t["key"], t["size"], t["links_outside"]) for t in m["topics"]] == [
        (t["key"], t["size"], t["links_outside"]) for t in clusters["topics"]
    ]
    [e] = m["edges"]
    assert (e["pairs"], e["relationships"], e["by_kind"]) == (2, 3, {"relation": 1, "frontmatter": 0, "link": 2})
    assert all(t["links_outside"] == e["pairs"] for t in m["topics"])
    assert m["summary"] == {"topics": 2, "linked_pairs": 1, "possible_pairs": 1, "standing_alone": 0}


def test_an_edge_is_found_by_any_note_of_its_topics(api):
    r = api.get("/api/knowledge/topic-map/edge", params={"a": "Evergreen/Trà đá.md", "b": "Evergreen/Moon.md"})
    assert r.status_code == 200
    d = r.json()
    assert [(p["source"]["title"], p["target"]["title"], p["kind"], p["relations"]) for p in d["pairs"]] == [
        ("Trà đá", "Star", "relation", ["support"]), ("Orbit", "Water", "link", []),
    ]
    swapped = api.get("/api/knowledge/topic-map/edge", params={"a": "Evergreen/Moon.md", "b": "Evergreen/Tea.md"})
    assert swapped.json() == d


@pytest.mark.parametrize("b", ["Evergreen/Alone.md", "Evergreen/Pot.md", "Evergreen/Nowhere.md"])
def test_no_edge_is_404(api, b):
    r = api.get("/api/knowledge/topic-map/edge", params={"a": "Evergreen/Tea.md", "b": b})
    assert r.status_code == 404 and r.json()["detail"]


def test_the_map_without_gds_says_so(api, monkeypatch):
    monkeypatch.setattr(feature, "gds_available", lambda client: False)
    m = api.get("/api/knowledge/topic-map")
    assert m.status_code == 200 and "GDS" in m.json()["error"]
    assert api.get("/api/knowledge/topic-map/edge", params={"a": "a", "b": "b"}).status_code == 404


# --- Bridge notes -----------------------------------------------------------------


def test_the_notes_joining_the_two_groups_are_the_bridges(api, db):
    r = api.get("/api/knowledge/bridge-notes").json()
    assert r["error"] is None and r["ranked"] == 13
    assert {b["title"] for b in r["rows"]} == {"Orbit", "Water", "Star", "Trà đá"}
    assert [b["rank"] for b in r["rows"]] == [1, 2, 3, 4]
    by_title = {b["title"]: b for b in r["rows"]}
    assert [(c["topic"]["label"], [n["title"] for n in c["notes"]]) for c in by_title["Orbit"]["connects"]] == [
        (by_title["Water"]["topic"]["label"], ["Water"]),
    ]
    pairs = sum(e["pairs"] for e in api.get("/api/knowledge/topic-map").json()["edges"])
    assert sum(len(c["notes"]) for b in r["rows"] for c in b["connects"]) == 2 * pairs
    assert gds_graphs(db) == 0


def test_a_book_linking_both_groups_is_a_bridge(synced):
    write(synced.vault.path, {"Literature/Sky book.md": ("book", "[[Star]] [[Planet]] [[Sky chapter]] [[Tea]]")})
    runner.run(synced)
    with GraphClient(synced.neo4j, read_only=True) as g:
        rows = cached_bridge_notes(Runtime(settings=synced, client=g)).rows
    assert ("Sky book", "book") in [(b.title, b.subtype) for b in rows]


def test_betweenness_counts_each_pair_of_notes_once(synced, db):
    """On a chain A - B - C, the one pair of other notes goes through B: a score of 1, not 2."""
    db.execute_query("MATCH (n) DETACH DELETE n")
    db.execute_query("CREATE (:Note {path: 'a'})-[:LINKS_TO]->(:Note {path: 'b'})<-[:LINKS_TO]-(:Note {path: 'c'})")
    with GraphClient(synced.neo4j, read_only=True) as g, links_graph(g, synced) as graph:
        rows = g.run_cypher(load_query("bridge_notes/betweenness"), graph=graph)
    assert {r["path"]: paths_share(r["score"], len(rows)) for r in rows} == {"a": 0, "b": 1, "c": 0}


def test_the_links_graph_is_dropped_when_its_query_fails(synced, db):
    with GraphClient(synced.neo4j, read_only=True) as g:
        with pytest.raises(ClientError):
            with links_graph(g, synced) as graph:
                g.run_cypher("CALL gds.betweenness.stream($graph, {nope: 1}) YIELD score RETURN score", graph=graph)
    assert gds_graphs(db) == 0


def test_bridge_notes_are_renewed_after_a_sync(synced):
    with GraphClient(synced.neo4j) as g:
        rt = Runtime(settings=synced, client=g)
        before = cached_bridge_notes(rt)
        assert cached_bridge_notes(rt) is before
        write(synced.vault.path, {"Evergreen/Leaf.md": ("concept", "[[Water]] [[Moon]]")})
        runner.run(synced)
        assert "Leaf" in {b.title for b in cached_bridge_notes(rt).rows} - {b.title for b in before.rows}


def test_bridge_notes_without_gds_say_so(api, monkeypatch):
    monkeypatch.setattr(feature, "gds_available", lambda client: False)
    r = api.get("/api/knowledge/bridge-notes")
    assert r.status_code == 200 and "GDS" in r.json()["error"] and r.json()["rows"] == []


# --- A note's linked notes ----------------------------------------------------------


def test_linked_notes_agree_with_the_topics_and_the_map(api):
    r = api.get("/api/note/linked", params={"path": "Evergreen/Orbit.md"}).json()
    [other] = [n for n in r["notes"] if n["title"] == "Water"]
    assert (other["relations"], other["sections"]) == ([{"name": "link", "kind": "link", "direction": "out"}], ["Notes"])
    assert {n["title"] for n in r["notes"]} == {"Star", "Planet", "Moon", "Water"}
    assert (r["links_to"], r["linked_from"]) == (1, 3)

    topics = {t["key"]: t for t in api.get("/api/knowledge/topic-clusters").json()["topics"]}
    [edge] = api.get("/api/knowledge/topic-map").json()["edges"]
    t = r["topic"]
    own = topics[t["topic"]["key"]]
    assert (t["topic_links_inside"], t["topic_links_outside"]) == (own["links_inside"], own["links_outside"])
    assert (t["links_inside"], t["links_outside"]) == (3, 1)
    assert [(b["topic"], b["notes"]) for b in t["bridges"]] == [(other["place"]["topic"], ["Evergreen/Water.md"])]
    assert {own["key"], other["place"]["topic"]["key"]} == {edge["a"], edge["b"]}


def test_linked_notes_show_a_relation_once_with_its_heading(api):
    r = api.get("/api/note/linked", params={"path": "Evergreen/Pot.md"}).json()
    first = r["notes"][0]
    assert (first["path"], [x["name"] for x in first["relations"]], first["sections"]) == ("Evergreen/Tea.md", ["belong-to", "support"], ["Notes"])


def test_linked_notes_without_a_topic_and_without_a_note(api, monkeypatch):
    ann = api.get("/api/note/linked", params={"path": "Reference/Ann.md"}).json()
    assert ann["topic"] is None
    assert [(n["title"], n["relations"][0]["name"], n["sections"]) for n in ann["notes"]] == [("Article", "authored-by", ["frontmatter: author"])]
    assert api.get("/api/note/linked", params={"path": "Evergreen/Nowhere.md"}).status_code == 404


def test_linked_notes_without_gds_still_list(api, monkeypatch):
    monkeypatch.setattr(feature, "gds_available", lambda client: False)
    r = api.get("/api/note/linked", params={"path": "Evergreen/Orbit.md"}).json()
    assert r["topic"] is None and len(r["notes"]) == 4
