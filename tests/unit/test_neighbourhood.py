"""The neighbourhood's breadth-first expansion, without Neo4j."""

from __future__ import annotations

from vaultgraph.features.neighbourhood import expand


# A small undirected graph: c - a, c - b, a - x, a - y, b - y, y - z
GRAPH = [("c", "a"), ("c", "b"), ("a", "x"), ("a", "y"), ("b", "y"), ("y", "z")]


def fetch(paths):
    rows = []
    for s, t in GRAPH:
        for here, other in ((s, t), (t, s)):
            if here in paths:
                rows.append({"other": other, "title": other, "label": "Evergreen", "subtype": None})
    return rows


def test_expand_one_and_two_rings():
    ring, refs, cut = expand("c", 1, 100, fetch)
    assert ring == {"c": 0, "a": 1, "b": 1} and not cut
    ring, refs, cut = expand("c", 2, 100, fetch)
    assert ring == {"c": 0, "a": 1, "b": 1, "x": 2, "y": 2} and not cut
    assert set(refs) == {"a", "b", "x", "y"}


def test_expand_cuts_the_ring_that_does_not_fit_keeping_the_best_connected():
    # y has two edges into ring 1 (from a and b), x one: with room for one, y stays.
    ring, _, cut = expand("c", 2, 4, fetch)
    assert ring == {"c": 0, "a": 1, "b": 1, "y": 2} and cut


def test_expand_stops_when_nothing_is_new():
    ring, _, cut = expand("z", 2, 100, lambda paths: [] if "z" not in paths else fetch(paths))
    assert ring == {"z": 0, "y": 1} and not cut
