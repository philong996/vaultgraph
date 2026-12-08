"""Pure parts of the note page features: edge grouping and the neighbourhood expansion."""

from __future__ import annotations

from vaultgraph.notes import entity_properties, expand, find_rank, group_edges


def edge(t, path, count=None):
    return {"type": t, "path": path, "title": path.rsplit("/", 1)[-1][:-3], "label": "Evergreen", "count": count}


def test_group_edges_puts_links_to_last_and_sorts_notes():
    groups = group_edges([
        edge("LINKS_TO", "E/b.md", 2), edge("BELONG_TO", "E/z.md", 1), edge("LINKS_TO", "E/a.md", 1),
        edge("AUTHORED_BY", "R/p.md"),
    ])
    assert [g.type for g in groups] == ["AUTHORED_BY", "BELONG_TO", "LINKS_TO"]
    assert [n.path for n in groups[-1].notes] == ["E/a.md", "E/b.md"]
    assert groups[-1].notes[1].count == 2
    assert groups[1].notes[0].count is None  # only LINKS_TO carries a count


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


def test_find_rank_matches_every_word_in_any_order_without_accents():
    assert find_rank("ca phe", "Cà phê phin", []) == 0  # starts with the query
    assert find_rank("phin ca", "Cà phê phin", []) == 1  # each word starts a word
    assert find_rank("he", "Cà phê phin", []) == 2  # inside a word
    assert find_rank("ca tea", "Cà phê phin", []) is None  # every word is needed
    assert find_rank("tanha", "Tham ái", ["Tanha"]) == 0  # an alias counts
    assert find_rank("tham tanha", "Tham ái", ["Tanha"]) is None  # in one name, not across
    assert find_rank("  ", "Cà phê", []) is None


def test_entity_properties_leave_out_what_does_not_apply():
    # A person stores the event fields too, empty; only what it has is shown, by name.
    person = {
        "path": "Reference/P.md", "title": "P", "subtype": "people", "tags": ["reference/people"],
        "years": [], "date": None, "occupation": ["philosopher"], "year_of_birth": -600, "year_of_death": 0,
        "change_type": None,
    }
    assert entity_properties(person) == {"occupation": ["philosopher"], "year_of_birth": -600, "year_of_death": 0}
    assert entity_properties({"active": False, "years": []}) == {"active": False}
