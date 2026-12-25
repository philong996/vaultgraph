"""One note's linked notes and the topics they reach, on hand-built topics and edges."""

from __future__ import annotations

from vaultgraph.features.linked_notes import MAX_NEARBY, build_linked_notes
from vaultgraph.features.topic_clusters import Topic, TopicClusters, TopicNote, TopicNaming
from vaultgraph.features.topic_map import topic_map

FRONTMATTER = {"AUTHORED_BY", "INVOLVES"}


def path(title: str) -> str:
    return f"Evergreen/{title}.md"


def topic(names: str, subtopics: list[str] = [], inside: int = 0, outside: int = 0) -> Topic:
    """A topic of one-letter notes, named after the first; `subtopics` the same way."""
    subs = [topic(s) for s in subtopics]
    return Topic(
        key=path(names[0]), label=names[0], label_type="Evergreen", size=len(names), by_label={"Evergreen": len(names)},
        naming=TopicNaming(rule="links", links=0, broadest=None, min_share=0.3),
        links_inside=inside, links_outside=outside,
        notes=[TopicNote(path=path(n), title=n, label="Evergreen", links=0) for n in names],
        subtopics=subs, no_subtopic=len(names) - sum(s.size for s in subs) if subs else 0,
    )


def build(*specs: str, topics: list[Topic] = [], me: str = "A"):
    """"A X" is a link from A to X, "A X SUPPORT" another edge, "A X LINKS_TO Notes" a link under Notes."""
    edges = []
    for spec in specs:
        s, t, kind, section = [*spec.split(), *["LINKS_TO", ""][len(spec.split()) - 2:]] if len(spec.split()) < 4 else spec.split()
        edges.append({"source": path(s), "target": path(t), "type": kind, "sections": [section] if kind == "LINKS_TO" else None})

    def end(e: dict, other: str) -> dict:
        p = e[other]
        return {**e, "path": p, "title": p[len("Evergreen/"):-3], "label": "Evergreen", "subtype": None}

    clusters = TopicClusters(topics=topics)
    return build_linked_notes(
        {"path": path(me), "title": me},
        [end(e, "target") for e in edges if e["source"] == path(me)], [end(e, "source") for e in edges if e["target"] == path(me)],
        clusters, topic_map(clusters, edges, FRONTMATTER), FRONTMATTER,
    )


def rows(found) -> list[tuple]:
    return [(n.title, [(r.name, r.kind, r.direction) for r in n.relations], n.sections) for n in found.notes]


def test_a_relation_and_its_plain_link_are_one_linked_note():
    found = build("A B SUPPORT", "A B LINKS_TO Notes", "B A LINKS_TO Content")
    assert rows(found) == [("B", [("support", "relation", "out")], ["Notes"])]  # the heading of the link the same way
    assert (found.links_to, found.linked_from) == (1, 1)


def test_links_both_ways_are_one_linked_note():
    found = build("A B LINKS_TO Notes", "B A")
    assert rows(found) == [("B", [("link", "link", "both")], ["Notes", ""])]


def test_every_relation_of_a_pair_is_listed_typed_first():
    found = build("A B AUTHORED_BY", "B A SUPPORT", "A B SUPPORT", "A B LINKS_TO Notes")
    assert rows(found)[0][1] == [("support", "relation", "both"), ("authored-by", "frontmatter", "out")]


def test_notes_are_typed_first_then_frontmatter_then_links_by_title():
    found = build("A Z SUPPORT", "A Y AUTHORED_BY", "C A", "A B")
    assert [n.title for n in found.notes] == ["Z", "Y", "B", "C"]


def test_links_to_itself_are_left_out():
    found = build("A A", "A B")
    assert ([n.title for n in found.notes], found.links_to, found.linked_from) == (["B"], 1, 0)


def test_the_topic_counts_its_links_and_the_bridges():
    found = build("A B", "A X", "Y A", "B X", "A M",
                  topics=[topic("AB", inside=1, outside=4), topic("XYZ"), topic("MN")])
    t = found.topic
    assert (t.links_inside, t.topic_links_inside, t.links_outside, t.topic_links_outside) == (1, 1, 3, 4)
    assert [(b.topic.label, b.notes) for b in t.bridges] == [("X", [path("X"), path("Y")]), ("M", [path("M")])]
    assert t.subtopic is None  # a topic that isn't split


def test_each_note_has_its_topic_and_subtopic():
    found = build("A C", "A E", "A X", "A Q", topics=[topic("ABCDE", ["AB", "CD"]), topic("XY")])
    places = {n.title: n.place and (n.place.topic.label, n.place.subtopic and n.place.subtopic.label) for n in found.notes}
    assert places == {"C": ("A", "C"), "E": ("A", "In no subtopic"), "X": ("X", None), "Q": None}
    assert found.topic.links_outside == 2  # Q too, though it is in no topic
    assert found.topic.subtopic.label == "A"


def test_nearby_are_the_subtopics_then_the_linked_topics_without_a_linked_note():
    topics = [topic("ABCDEF", ["AB", "CD", "EF"]), topic("XY"), topic("MN"), topic("PQ"), topic("ST")]
    found = build("A C", "A X", "B M", "B P", "B Q", topics=topics)
    # Not A's own subtopic, though it has no link there; not S, which nothing links to.
    assert [(n.kind, n.label) for n in found.topic.nearby] == [("subtopic", "E"), ("topic", "P"), ("topic", "M")]


def test_nearby_is_limited():
    others = "CDEFGHIJKLMN"
    found = build(*[f"B {o}" for o in others], topics=[topic("AB"), *[topic(o) for o in others]])
    assert len(found.topic.nearby) == MAX_NEARBY


def test_a_note_in_no_topic_still_has_its_list():
    found = build("A X", topics=[topic("XY")])
    assert (found.topic, [n.title for n in found.notes]) == (None, ["X"])
