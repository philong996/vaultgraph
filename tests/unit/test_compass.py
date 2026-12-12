"""The compass: a note's edges placed around it, without Neo4j."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vaultgraph.config import RelationsConfig, load_settings
from vaultgraph.features.compass import Compass, build_compass

CFG = load_settings().relations.compass
ME = {"path": "Evergreen/Me.md", "title": "Me", "label": "Evergreen", "subtype": "concept"}
OPPOSITE = {"north": "south", "south": "north", "west": "west", "east": "east"}


def edge(edge_type, title, subtype="concept", count=None, folder="Evergreen"):
    return {"type": edge_type, "path": f"{folder}/{title}.md", "title": title, "label": folder,
            "subtype": subtype, "count": count}


def compass(out=(), inn=(), unresolved=()) -> Compass:
    return build_compass(ME, list(out), list(inn), list(unresolved), CFG)


def sides(c: Compass):
    return {s.side: s for s in (c.north, c.south, c.west, c.east)}


def placed(c: Compass) -> set[tuple[str, str, str, str]]:
    """(side, label, direction, note title) for every note on a side."""
    return {(s.side, r.label, r.direction, n.title) for s in sides(c).values() for r in s.rows for n in r.notes}


@pytest.mark.parametrize("key", list(CFG.relations))
def test_each_relation_lands_on_its_side_from_either_note(key):
    rel = CFG.relations[key]
    t = key.upper().replace("-", "_")
    out = placed(compass(out=[edge(t, "X")]))
    inn = placed(compass(inn=[edge(t, "X")]))
    if rel.name == rel.inverse:
        assert out == inn == {(rel.side, rel.name, "both", "X")}
    else:
        assert out == {(rel.side, rel.name, "out", "X")}
        assert inn == {(OPPOSITE[rel.side], rel.inverse, "in", "X")}


def test_written_here_reads_up_written_there_reads_down():
    c = compass(out=[edge("BELONG_TO", "Group")], inn=[edge("BELONG_TO", "Member"), edge("LEAD_TO", "Cause")])
    assert placed(c) == {
        ("north", "Belongs to", "out", "Group"),
        ("south", "Members", "in", "Member"),
        ("north", "Follows from", "in", "Cause"),
    }
    # On one side, name rows come before inverse rows.
    assert [r.label for r in c.north.rows] == ["Belongs to", "Follows from"]


def test_a_symmetric_relation_written_in_both_notes_shows_once():
    c = compass(out=[edge("SIMILAR_TO", "Twin")], inn=[edge("SIMILAR_TO", "Twin"), edge("SIMILAR_TO", "Other")])
    (row,) = c.west.rows
    assert (row.label, row.direction, [n.title for n in row.notes]) == ("Similar to", "both", ["Other", "Twin"])


def test_support_reads_differently_from_each_end():
    c = compass(out=[edge("SUPPORT", "Claim")], inn=[edge("SUPPORT", "Evidence")])
    assert [(r.label, [n.title for n in r.notes]) for r in c.west.rows] == [("Supports", ["Claim"]), ("Supported by", ["Evidence"])]


def test_a_note_under_two_relations_shows_under_both():
    c = compass(out=[edge("BELONG_TO", "X"), edge("CONTRIBUTE_TO", "X")])
    assert [r.label for r in c.north.rows] == ["Belongs to", "Contributes to"]


def test_plain_links_drop_their_typed_twins_in_either_direction():
    c = compass(
        out=[edge("BELONG_TO", "Parent"), edge("LINKS_TO", "Parent", count=1), edge("LINKS_TO", "Child", count=2),
             edge("LINKS_TO", "Plain", count=3)],
        inn=[edge("BELONG_TO", "Child"), edge("LINKS_TO", "Child", count=1), edge("LINKS_TO", "Back", count=1)],
    )
    assert [(n.title, n.count) for n in c.links_out] == [("Plain", 3)]
    assert [n.title for n in c.links_in] == ["Back"]


def test_frontmatter_edges_go_to_other_and_missing_notes_to_unresolved():
    c = compass(
        out=[edge("AUTHORED_BY", "Ann", subtype="person", folder="Reference"),
             edge("LINKS_TO", "Ann", subtype="person", folder="Reference", count=1)],
        inn=[edge("INVOLVES", "Meetup", subtype="event", folder="Reference")],
        unresolved=["zeta", "Ánh"],
    )
    assert [(r.label, r.direction, [n.title for n in r.notes]) for r in c.other] == [
        ("authored-by", "out", ["Ann"]), ("involves", "in", ["Meetup"]),
    ]
    assert c.links_out == [] and c.unresolved == ["Ánh", "zeta"]


def test_every_note_keeps_its_label_and_subtype():
    c = compass(out=[edge("BELONG_TO", "Group", subtype="concept"), edge("LINKS_TO", "Bare", subtype=None)])
    assert (c.label, c.subtype) == ("Evergreen", "concept")
    assert [(n.label, n.subtype) for n in c.north.rows[0].notes] == [("Evergreen", "concept")]
    assert [n.subtype for n in c.links_out] == [None]


def test_an_empty_side_carries_its_questions_and_its_name():
    c = compass(out=[edge("BELONG_TO", "Group")])
    s = sides(c)
    assert s["north"].questions == [] and s["north"].name == CFG.sides["north"]
    assert s["south"].questions == [CFG.relations[k].question for k in ("lead-to", "raise-question", "depend-on")]
    assert s["east"].questions == [CFG.relations[k].question for k in ("opposite-to", "compete-with")]


def test_notes_sort_by_title_with_accents_folded():
    c = compass(inn=[edge("CONTRIBUTE_TO", t) for t in ("Chánh Ngữ", "Chánh Định", "Chánh Mạng")])
    assert [n.title for n in c.south.rows[0].notes] == ["Chánh Định", "Chánh Mạng", "Chánh Ngữ"]


def test_links_to_itself_are_left_out():
    me = edge("SIMILAR_TO", "Me")
    c = compass(out=[me, {**me, "type": "LINKS_TO"}], inn=[me])
    assert placed(c) == set() and c.links_out == [] and c.links_in == []


def test_the_counts_agree_with_the_edges():
    out = [edge("BELONG_TO", "A"), edge("LINKS_TO", "A", count=1), edge("SIMILAR_TO", "B"), edge("LINKS_TO", "B", count=1),
           edge("LINKS_TO", "C", count=1), edge("AUTHORED_BY", "D"), edge("LINKS_TO", "D", count=1)]
    inn = [edge("SIMILAR_TO", "B"), edge("LINKS_TO", "B", count=1), edge("LEAD_TO", "E"), edge("LINKS_TO", "E", count=1),
           edge("LINKS_TO", "F", count=1)]
    c = compass(out, inn)
    shown = (sum(len(r.notes) for s in sides(c).values() for r in s.rows) + len(c.links_out) + len(c.links_in)
             + sum(len(r.notes) for r in c.other))
    distinct = {("out", e["type"], e["path"]) for e in out} | {("in", e["type"], e["path"]) for e in inn}
    typed_pairs = {e["path"] for e in out + inn if e["type"] != "LINKS_TO"}
    twins = {k for k in distinct if k[1] == "LINKS_TO" and k[2] in typed_pairs}
    symmetric_repeats = {("in", "SIMILAR_TO", "Evergreen/B.md")}
    assert shown == len(distinct) - len(twins) - len(symmetric_repeats)


# --- Config --------------------------------------------------------------------------


def relations_cfg(**compass_changes):
    vocab = ["belong-to", "similar-to"]
    cfg = {
        "sides": {"north": "Up", "south": "Down", "west": "Alike", "east": "Against"},
        "relations": {
            "belong-to": {"side": "north", "name": "Belongs to", "inverse": "Members", "question": "Which group?"},
            "similar-to": {"side": "west", "name": "Similar to", "inverse": "Similar to", "question": "Alike?"},
        },
    }
    cfg.update(compass_changes)
    return RelationsConfig(vocabulary=vocab, compass=cfg)


def test_the_shipped_config_places_every_vocabulary_relation():
    s = load_settings()
    assert set(s.relations.compass.relations) == set(s.relations.vocabulary)


def test_a_vocabulary_relation_with_no_compass_entry_fails():
    with pytest.raises(ValidationError, match="no entry for similar-to"):
        relations_cfg(relations={"belong-to": {"side": "north", "name": "B", "inverse": "M", "question": "?"}})


def test_a_compass_entry_outside_the_vocabulary_fails():
    rels = relations_cfg().compass.model_dump()["relations"]
    rels["lead-to"] = {"side": "south", "name": "Leads to", "inverse": "Follows from", "question": "?"}
    with pytest.raises(ValidationError, match="lead-to, which is not in the vocabulary"):
        relations_cfg(relations=rels)


def test_an_unknown_side_fails():
    rels = relations_cfg().compass.model_dump()["relations"]
    rels["belong-to"]["side"] = "up"
    with pytest.raises(ValidationError, match="belong-to"):
        relations_cfg(relations=rels)


def test_a_side_with_no_name_fails():
    with pytest.raises(ValidationError, match="needs a name for east"):
        relations_cfg(sides={"north": "Up", "south": "Down", "west": "Alike"})
