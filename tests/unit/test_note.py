"""Pure parts of the note feature: edge grouping and entity properties."""

from __future__ import annotations

from vaultgraph.features.note import entity_properties, group_edges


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


def test_entity_properties_leave_out_what_does_not_apply():
    # A person stores the event fields too, empty; only what it has is shown, by name.
    person = {
        "path": "Reference/P.md", "title": "P", "subtype": "people", "tags": ["reference/people"],
        "years": [], "date": None, "occupation": ["philosopher"], "year_of_birth": -600, "year_of_death": 0,
        "change_type": None,
    }
    assert entity_properties(person) == {"occupation": ["philosopher"], "year_of_birth": -600, "year_of_death": 0}
    assert entity_properties({"active": False, "years": []}) == {"active": False}
