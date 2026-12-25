"""Bridge notes, on hand-built topics, pairs, and betweenness scores."""

from __future__ import annotations

from vaultgraph.features.bridge_notes import Cutoffs, bridge_notes, cutoff, filter_bridge_notes, kind, paths_share, spread
from vaultgraph.features.topic_clusters import Topic, TopicClusters, TopicNote, TopicNaming


def path(title: str) -> str:
    return f"Evergreen/{title}.md"


def topic(names: str, label: str = "Evergreen", subtype: str = "concept") -> Topic:
    """A topic of one-letter notes, named after the first."""
    return Topic(
        key=path(names[0]), label=names[0], label_type=label, size=len(names), by_label={label: len(names)},
        naming=TopicNaming(rule="links", links=0, broadest=None, min_share=0.3),
        links_inside=0, links_outside=0, notes=[TopicNote(path=path(n), title=n, label=label, subtype=subtype, links=0) for n in names],
    )


CLUSTERS = TopicClusters(topics=[topic("ABCD"), topic("XYZ"), topic("MN")])


def bridges(*pairs: str, clusters: TopicClusters = CLUSTERS, **scores: float):
    """"AX" links A and X. Every linked note has a score, 0 unless given."""
    found = {path(n): scores.get(n, 0.0) for p in pairs for n in p}
    return bridge_notes(clusters, [(path(p[0]), path(p[1])) for p in pairs], found)


def test_only_a_link_to_another_topic_makes_a_bridge():
    r = bridges("AB", "BC", "CX", "BQ", B=9, C=5, X=1)  # Q is in no topic
    assert [(b.title, b.rank) for b in r.rows] == [("C", 1), ("X", 2)]
    assert r.ranked == 5


def test_connections_have_the_notes_and_topics_at_the_other_end_most_notes_first():
    [a] = [b for b in bridges("AB", "AM", "AZ", "AX").rows if b.title == "A"]
    assert a.topic.label == "A"
    assert [(c.topic.label, [n.title for n in c.notes]) for c in a.connects] == [("X", ["X", "Z"]), ("M", ["M"])]
    assert a.linked == 4


def test_spread():
    assert spread([5]) == 0
    assert spread([1, 1]) == 0.5
    assert spread([4, 1]) == 0.32
    assert spread([]) == 0
    [a] = [b for b in bridges("AX", "AB", "AQ").rows if b.title == "A"]
    assert a.spread == 0.5  # the note in no topic isn't in it


def test_paths_is_a_share_of_the_pairs_of_other_notes():
    assert paths_share(3, 4) == 1  # all 3 pairs of the 3 other notes
    assert paths_share(1.5, 4) == 0.5
    assert paths_share(0, 2) == 0 and paths_share(0, 0) == 0  # no two others


def test_the_highest_betweenness_comes_first_then_by_path():
    assert [b.title for b in bridges("AX", "BY", "CZ", Y=2, C=1, Z=1).rows] == ["Y", "C", "Z", "A", "B", "X"]


def test_books_and_courses_are_listed_as_any_note():
    clusters = TopicClusters(topics=[topic("AB"), topic("XY", "Literature", "book")])
    assert [(b.title, b.label, b.subtype) for b in bridges("AX", clusters=clusters, X=1).rows] == [
        ("X", "Literature", "book"), ("A", "Evergreen", "concept"),
    ]


def test_every_pair_between_topics_is_counted_from_both_ends():
    r = bridges("AB", "AX", "BX", "CM", "YN", "DQ")
    assert sum(len(c.notes) for b in r.rows for c in b.connects) == 2 * 4


def test_no_topics_and_no_gds():
    assert bridge_notes(TopicClusters(), [], {}).rows == []
    assert bridge_notes(TopicClusters(error="no GDS"), [], {}).error == "no GDS"


def test_the_cutoff_is_the_smallest_value_at_or_above_the_percentile():
    assert cutoff([0.1, 0.2, 0.3, 0.4, 0.5], 75) == 0.4  # the 75th percentile, 0.4, is a value
    assert cutoff([0.0, 0.0, 0.1, 1.0], 75) == 1.0  # at 0.325, the next value up
    assert cutoff([0.44, 0.44, 0.44, 0.1], 75) == 0.44  # ties: every note at the cutoff is high
    assert cutoff([0.3], 75) == 0.3  # one note: high on both


def test_the_kind_comes_from_which_values_are_high():
    cut = Cutoffs(percentile=75, paths=0.05, spread=0.4)
    assert kind(0.05, 0.4, cut) == "Key connector"  # at the cutoff counts as high
    assert kind(0.2, 0.1, cut) == "Main exit"
    assert kind(0.01, 0.5, cut) == "Possible connection"
    assert kind(0.049, 0.39, cut) == "Local note"


def test_each_note_gets_its_kind_from_the_cutoffs_of_all_bridge_notes():
    r = bridges("AX", "AY", "AB", "BM", "CZ", A=6, B=4, X=1, C=0.5)
    assert r.cutoffs is not None and r.cutoffs.percentile == 75
    assert r.cutoffs.paths == cutoff([b.paths for b in r.rows], 75)
    assert r.cutoffs.spread == cutoff([b.spread for b in r.rows], 75)
    assert {b.kind for b in r.rows} >= {"Key connector", "Local note"}
    for b in r.rows:
        assert b.kind == kind(b.paths, b.spread, r.cutoffs), b.title
    assert bridge_notes(CLUSTERS, [], {}).cutoffs is None


def test_filters_keep_the_rank_among_all():
    clusters = TopicClusters(topics=[topic("ABCD"), topic("XYZ", "Literature", "book"), topic("MN")])
    r = bridges("AX", "BY", "AM", clusters=clusters, X=9, A=5, M=3, Y=2, B=1)

    def kept(**by):
        return [(b.title, b.rank) for b in filter_bridge_notes(r, **by)]

    assert kept() == [("X", 1), ("A", 2), ("M", 3), ("Y", 4), ("B", 5)]
    assert kept(type="Literature") == kept(subtype=" Book ") == [("X", 1), ("Y", 4)]
    assert kept(topic_key=path("A")) == [("A", 2), ("B", 5)]
    assert kept(type="Literature", topic_key=path("A")) == []
    for k in {b.kind for b in r.rows}:
        assert kept(kind=k) == [(b.title, b.rank) for b in r.rows if b.kind == k]
