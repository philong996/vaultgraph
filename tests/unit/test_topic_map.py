"""The links between topics, on hand-built topics and edges."""

from __future__ import annotations

import pytest

from vaultgraph.features.topic_clusters import Topic, TopicClusters, TopicNote, TopicNaming, build_topics
from vaultgraph.features.topic_map import NotFound, NotInTopic, build_topic_table, topic_edge_detail, topic_map, topic_of

FRONTMATTER = {"AUTHORED_BY", "INVOLVES"}


def path(title: str) -> str:
    return f"Evergreen/{title}.md"


def topic(names: str, subtopics: list[str] = []) -> Topic:
    """A topic of one-letter notes, named after the first; `subtopics` the same way."""
    subs = [topic(s) for s in subtopics]
    return Topic(
        key=path(names[0]), label=names[0], label_type="Evergreen", size=len(names), by_label={"Evergreen": len(names)},
        naming=TopicNaming(rule="links", links=0, broadest=None, min_share=0.3),
        links_inside=0, links_outside=0, notes=[TopicNote(path=path(n), title=n, label="Evergreen", links=0) for n in names],
        subtopics=subs, no_subtopic=len(names) - sum(s.size for s in subs) if subs else 0,
    )


def edges(*specs: str) -> list[dict]:
    """"A X" is a link, "A X SUPPORT" another edge."""
    parts = [s.split() for s in specs]
    return [{"source": path(p[0]), "target": path(p[1]), "type": p[2] if len(p) > 2 else "LINKS_TO"} for p in parts]


ABCD, XYZ, MN = topic("ABCD"), topic("XYZ"), topic("MN")
CLUSTERS = TopicClusters(topics=[ABCD, XYZ, MN])


def detail(*specs: str, clusters: TopicClusters = CLUSTERS, a: str = "A", b: str = "X"):
    return topic_edge_detail(clusters, edges(*specs), FRONTMATTER, path(a), path(b))


def test_every_kind_makes_an_edge_and_counts_under_its_own_kind():
    for spec, kind in (("A X", "link"), ("A X SUPPORT", "relation"), ("A X AUTHORED_BY", "frontmatter"), ("A X INVOLVES", "frontmatter")):
        [e] = topic_map(CLUSTERS, edges(spec), FRONTMATTER).edges
        assert (e.pairs, e.relationships, getattr(e.by_kind, kind)) == (1, 1, 1)


def test_a_pair_counts_once_however_many_edges_join_it():
    [e] = topic_map(CLUSTERS, edges("A X", "X A", "A X SUPPORT", "B X", "A B"), FRONTMATTER).edges
    assert (e.a, e.b, e.pairs, e.relationships) == (path("A"), path("X"), 2, 4)
    assert e.by_kind.model_dump() == {"relation": 1, "frontmatter": 0, "link": 3}
    assert e.normalized == 0.58  # 2 / sqrt(4 * 3)


def test_summary_and_topics_standing_alone():
    m = topic_map(CLUSTERS, edges("A X", "M N", "M Q"), FRONTMATTER)  # Q is in no topic
    assert m.summary.model_dump() == {"topics": 3, "linked_pairs": 1, "possible_pairs": 3, "standing_alone": 1}
    assert [t.key for t in m.topics] == [path("A"), path("X"), path("M")]


def test_edges_are_strongest_first_then_the_one_with_a_typed_relation():
    m = topic_map(CLUSTERS, edges("A X", "M X", "M X SUPPORT", "A M", "B M"), FRONTMATTER)
    assert [(e.a, e.b) for e in m.edges] == [(path("A"), path("M")), (path("M"), path("X")), (path("A"), path("X"))]


def test_empty_and_unavailable_topics():
    assert topic_map(TopicClusters(), [], FRONTMATTER).summary.possible_pairs == 0
    assert topic_map(TopicClusters(error="no GDS"), [], FRONTMATTER).error == "no GDS"


def test_pairs_list_typed_relations_first_then_frontmatter_then_links():
    d = detail("A X", "B Y", "B Y AUTHORED_BY", "C Z", "Z C SUPPORT")
    assert [(p.source.title, p.target.title, p.kind, p.relations, p.both_ways) for p in d.pairs] == [
        ("Z", "C", "relation", ["support"], True),  # in the direction of the typed relation
        ("B", "Y", "frontmatter", ["authored-by"], False),
        ("A", "X", "link", [], False),
    ]
    assert len(d.pairs) == d.edge.pairs


def test_top_notes_rank_by_pairs_then_typed_pairs_then_path():
    d = detail("A X", "A Y", "B Z", "C Z SUPPORT", "C Z")
    assert [(n.title, n.count) for n in d.top_notes] == [("Z", 2), ("A", 2), ("C", 1), ("B", 1), ("X", 1)]


def test_subtopic_pairs_name_a_whole_topic_and_notes_in_no_subtopic():
    split = TopicClusters(topics=[topic("ABCD", ["AB"]), XYZ])
    d = detail("A X", "B Y", "D Z", clusters=split)
    assert [(p.a.key, p.a.label, p.b.key, p.b.label, p.count) for p in d.subtopic_pairs] == [
        (path("A"), "A", None, "X", 2), (None, "In no subtopic", None, "X", 1),
    ]


def test_the_map_keeps_each_subtopics_notes_by_type():
    split = topic("ABCD", ["AB", "CD"])
    [t] = topic_map(TopicClusters(topics=[split]), [], FRONTMATTER).topics
    assert [(s.size, s.by_label, s.links_inside) for s in t.subtopics] == [
        (s.size, s.by_label, s.links_inside) for s in split.subtopics
    ]


def test_any_note_addresses_its_topic_in_either_order():
    specs = ("A X", "B Y SUPPORT")
    assert detail(*specs) == detail(*specs, a="Z", b="D")


@pytest.mark.parametrize("a, b", [("A", "Q"), ("A", "B"), ("A", "M")])  # in no topic, in one topic, not linked
def test_no_edge_between_the_notes_topics(a, b):
    with pytest.raises(NotFound):
        detail("A X", a=a, b=b)


def test_a_topics_edges_add_up_to_its_links_outside():
    titles = "ABCXYZMNOQ"
    rows = edges("A B", "B C", "X Y", "Y Z", "M N", "N O", "A X", "X A", "B Y SUPPORT", "C M", "Z O", "A Q")
    pairs = sorted({tuple(sorted((r["source"], r["target"]))) for r in rows})
    groups = {path(t): i for i, g in enumerate(("ABC", "XYZ", "MNO", "Q")) for t in g}
    notes = [{"path": path(t), "title": t, "label": "Evergreen", "subtype": "concept"} for t in titles]
    clusters = build_topics(groups, notes, pairs, 3)
    m = topic_map(clusters, rows, FRONTMATTER)
    to_small = {path("B"): 1}  # A -> Q, whose group is too small to be a topic; B is the key of A's topic
    for t in m.topics:
        assert sum(e.pairs for e in m.edges if t.key in (e.a, e.b)) + to_small.get(t.key, 0) == t.links_outside
    for e in m.edges:
        assert sum(e.by_kind.model_dump().values()) == e.relationships
        assert len(topic_edge_detail(clusters, rows, FRONTMATTER, e.a, e.b).pairs) == e.pairs


def test_the_table_counts_subtopics_and_linked_topics():
    clusters = TopicClusters(topics=[topic("ABCD", ["AB", "CD"]), XYZ, MN], in_topics=9, in_small_groups=2, small_groups=1, no_links=4)
    t = build_topic_table(clusters, topic_map(clusters, edges("A X", "B X", "A M"), FRONTMATTER))
    assert t.notes.model_dump() == {"in_topics": 9, "in_small_groups": 2, "no_links": 4}
    assert [(r.key, r.size, r.subtopics, r.linked_topics) for r in t.topics] == [
        (path("A"), 4, 2, 2), (path("X"), 3, 0, 1), (path("M"), 2, 0, 1),
    ]


def test_a_topic_by_any_of_its_notes():
    clusters = TopicClusters(topics=[topic("ABCD", ["AB", "CD"]), XYZ])
    for note in "ACD":  # its key, a subtopic's key, any other note
        assert topic_of(clusters, path(note), 5).key == path("A")
    with pytest.raises(NotInTopic, match="fewer than 5 notes"):
        topic_of(clusters, path("Q"), 5)
