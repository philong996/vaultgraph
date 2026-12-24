"""One note's place among the topics, on hand-built topics and edges."""

from __future__ import annotations

from tests.unit.test_linked_notes import FRONTMATTER, build, path, topic
from vaultgraph.features.bridge_notes import bridge_notes
from vaultgraph.features.note_topic import build_note_topic
from vaultgraph.features.topic_clusters import TopicClusters
from vaultgraph.features.topic_map import build_topic_table, topic_map, topics_by_note

SPLIT = topic("ABCDE", ["AB", "CD"], inside=3, outside=2)  # E is in no subtopic
TOPICS = [SPLIT, topic("XYZ"), topic("MN")]
LINKS = ("A B", "A X", "A Y", "A M", "E A", "Y Z")


def info(me: str, topics=TOPICS):
    clusters = TopicClusters(topics=topics)
    pairs = [(path(a), path(b)) for a, b in (link.split() for link in LINKS)]
    edges = [{"source": a, "target": b, "type": "LINKS_TO"} for a, b in pairs]
    bridges = bridge_notes(clusters, pairs, {path("A"): 5.0, path("X"): 1.0})
    found = build_note_topic(
        path(me), build(*LINKS, topics=topics, me=me).topic, topics_by_note(clusters).get(path(me)),
        build_topic_table(clusters, topic_map(clusters, edges, FRONTMATTER)).topics, bridges.rows,
    )
    return found, next((b for b in bridges.rows if b.path == path(me)), None)


def test_a_bridge_note_in_a_subtopic():
    n, row = info("A")
    assert (n.topic.key, n.topic.size, n.topic.subtopics, n.topic.linked_topics) == (path("A"), 5, 2, 2)
    assert (n.topic.links_inside, n.topic.links_outside) == (3, 2)  # the whole topic's
    assert n.subtopic.model_dump() == {"key": path("A"), "label": "A", "size": 2}
    assert (n.links_inside, n.links_outside) == (2, 3)
    assert (n.bridge.rank, n.bridge.kind, n.bridge.paths, n.bridge.spread) == (1, row.kind, row.paths, row.spread)
    assert [(c.topic.label, c.notes) for c in n.bridge.connects] == [("X", [path("X"), path("Y")]), ("M", [path("M")])]


def test_a_note_in_no_subtopic_of_a_split_topic_and_with_no_bridge():
    n, _ = info("E")
    assert n.subtopic is None and n.topic.subtopics == 2
    assert (n.links_inside, n.links_outside, n.bridge) == (1, 0, None)


def test_a_note_in_a_topic_that_is_not_split():
    n, _ = info("Z")
    assert n.subtopic is None and n.topic.subtopics == 0


def test_a_note_in_no_topic_has_nothing_but_its_path():
    n, _ = info("Q")
    assert n.model_dump() == {"note": path("Q"), "topic": None, "subtopic": None, "links_inside": None,
                              "links_outside": None, "bridge": None}


def test_a_topic_named_after_another_note_than_its_key():
    named = topic("XYZ").model_copy(update={"label": "Y"})
    n, _ = info("Z", [SPLIT, named, topic("MN")])
    assert (n.topic.key, n.topic.label) == (path("X"), "Y")
