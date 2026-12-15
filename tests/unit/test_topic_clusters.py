"""Topics built from Leiden's groups, on hand-built rows."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vaultgraph.config import TopicLayer, TopicsConfig
from vaultgraph.features.topic_clusters import build_topics


def note(title: str, label: str = "Evergreen", subtype: str = "concept") -> dict:
    return {"path": f"{label}/{title}.md", "title": title, "label": label, "subtype": subtype}


def build(groups: list[list[dict]], links: list[tuple[str, str]], alone: list[dict] = [], min_size: int = 3):
    notes = [n for g in groups for n in g] + alone
    path = {n["title"]: n["path"] for n in notes}
    communities = {n["path"]: i for i, g in enumerate(groups) for n in g}
    return build_topics(communities, notes, [(path[a], path[b]) for a, b in links], min_size)


A, B, C, D = (note(t) for t in "ABCD")
X, Y, Z = (note(t) for t in "XYZ")


def test_a_group_below_the_minimum_size_is_counted_not_listed():
    r = build([[A, B, C], [X, Y]], [("A", "B"), ("B", "C"), ("X", "Y")], alone=[Z])
    assert [t.key for t in r.topics] == ["Evergreen/B.md"]
    assert (r.in_topics, r.in_small_groups, r.small_groups, r.no_links) == (3, 2, 1, 1)
    assert r.in_topics + r.in_small_groups + r.no_links == 6


def test_notes_and_label_follow_links_inside_the_topic_then_path():
    # A has the most links, but only one of them inside its topic.
    r = build([[A, B, C, D], [X, Y, Z]], [("A", "B"), ("B", "C"), ("B", "D"), ("C", "D"), ("A", "X"), ("A", "Y"), ("A", "Z")])
    [t, other] = r.topics
    assert [(n.title, n.links) for n in t.notes] == [("B", 3), ("C", 2), ("D", 2), ("A", 1)]
    assert t.key == "Evergreen/B.md" and t.label == "B"
    assert (t.links_inside, t.links_outside) == (4, 3)
    assert (other.links_inside, other.links_outside) == (0, 3)


def test_a_book_does_not_name_a_topic_but_can_be_its_key():
    book = note("Book", "Literature", "book")
    r = build([[book, A, B, C]], [("Book", "A"), ("Book", "B"), ("Book", "C"), ("A", "B")])
    assert r.topics[0].key == "Literature/Book.md"
    assert (r.topics[0].label, r.topics[0].label_type) == ("A", "Evergreen")
    assert r.topics[0].by_label == {"Literature": 1, "Evergreen": 3}


def test_the_most_linked_of_evergreen_and_reference_notes_names_a_topic():
    tool = note("Tool", "Reference", "tool")
    r = build([[A, B, tool]], [("Tool", "A"), ("Tool", "B")])
    assert (r.topics[0].label, r.topics[0].label_type) == ("Tool", "Reference")
    r = build([[A, B, tool]], [("A", "Tool"), ("A", "B")])
    assert (r.topics[0].label, r.topics[0].label_type) == ("A", "Evergreen")


def test_a_topic_without_evergreen_notes_is_named_after_a_reference_note_then_any_note():
    book, tool, person = note("Book", "Literature", "book"), note("Tool", "Reference", "tool"), note("Ann", "Reference", "person")
    r = build([[book, tool, person]], [("Book", "Tool"), ("Book", "Ann")])
    assert r.topics[0].key == "Literature/Book.md" and (r.topics[0].label, r.topics[0].label_type) == ("Ann", "Reference")
    article, chapter = note("Article", "Literature", "article"), note("Chapter", "Literature", "book-chapter")
    r = build([[article, book, chapter]], [("Book", "Article"), ("Book", "Chapter")])
    assert (r.topics[0].label, r.topics[0].label_type) == ("Book", "Literature")


def test_topics_are_sorted_by_size_then_key():
    r = build([[X, Y, Z], [A, B, C]], [("X", "Y"), ("Y", "Z"), ("A", "B"), ("B", "C")])
    assert [t.key for t in r.topics] == ["Evergreen/B.md", "Evergreen/Y.md"]
    bigger = build([[A, B, C], [X, Y, Z, D]], [("X", "Y")])
    assert [t.size for t in bigger.topics] == [4, 3]


def test_no_notes_and_no_links():
    assert build_topics({}, [], [], 5).topics == []
    assert build([], [], alone=[A, B]).no_links == 2


@pytest.mark.parametrize("bad", [
    {"layers": []}, {"layers": [{"gamma": 0}]}, {"typed_weight": 0.5}, {"min_size": 1},
    {"layers": [{"gamma": 1, "split_above": 30}]},  # the first layer splits nothing
    {"layers": [{"gamma": 1}, {"gamma": 1, "split_above": 9}]},  # can't give two subtopics of 5
])
def test_settings_out_of_range_are_refused(bad):
    with pytest.raises(ValidationError):
        TopicsConfig(**bad)


def test_a_later_layer_splits_above_30_notes_unless_told_otherwise():
    layers = TopicsConfig(layers=[{"gamma": 1}, {"gamma": 0.5}, {"gamma": 0.5, "split_above": 12}]).layers
    assert [x.split_above for x in layers] == [None, 30, 12]


def split(titles: str, links: list[str], groups: dict[str, list[str]], layers: list[TopicLayer], outside: str = ""):
    """One topic of one-letter notes, its size-2 subtopics set by `groups`: topic -> its groups."""
    notes = [note(t) for t in titles + outside]
    path = {n["title"]: n["path"] for n in notes}
    communities = {path[t]: 0 for t in titles} | {path[t]: 1 for t in outside}

    def group(paths, gamma):
        found = groups["".join(sorted(t for t in path if path[t] in paths))]
        return {path[t]: i for i, g in enumerate(found) for t in g}

    return build_topics(communities, notes, [(path[a], path[b]) for a, b in links], 2, layers, group).topics[0]


def titles_of(topic) -> list[str]:
    return ["".join(sorted(n.title for n in t.notes)) for t in topic.subtopics]


def test_a_topic_is_split_only_above_the_limit():
    links, groups = ["AB", "BC", "CD", "DE"], {"ABCDE": ["ABC", "DE"]}
    assert titles_of(split("ABCDE", links, groups, [TopicLayer(gamma=1, split_above=4)])) == ["ABC", "DE"]
    assert split("ABCDE", links, groups, [TopicLayer(gamma=1, split_above=5)]).subtopics == []


def test_a_split_into_one_subtopic_is_dropped():
    t = split("ABCD", ["AB", "BC", "CD"], {"ABCD": ["ABC", "D"]}, [TopicLayer(gamma=1, split_above=2)])
    assert t.subtopics == [] and t.no_subtopic == 0


def test_notes_in_no_subtopic_are_counted_and_links_out_of_the_topic_are_outside():
    t = split("ABCDE", ["AB", "CD", "BC", "DE", "AX"], {"ABCDE": ["AB", "CD", "E"]}, [TopicLayer(gamma=1, split_above=4)], outside="X")
    assert titles_of(t) == ["AB", "CD"]
    assert t.no_subtopic == 1 and sum(s.size for s in t.subtopics) + t.no_subtopic == t.size
    # A-B inside; B-C to the other subtopic and A-X out of the topic.
    assert (t.subtopics[0].links_inside, t.subtopics[0].links_outside) == (1, 2)


def test_a_third_layer_splits_the_subtopics():
    layers = [TopicLayer(gamma=1, split_above=5), TopicLayer(gamma=1, split_above=3)]
    t = split("ABCDEF", ["AB", "BC", "CD", "DE", "EF"], {"ABCDEF": ["ABCD", "EF"], "ABCD": ["AB", "CD"]}, layers)
    assert titles_of(t) == ["ABCD", "EF"]
    assert titles_of(t.subtopics[0]) == ["AB", "CD"] and t.subtopics[1].subtopics == []
