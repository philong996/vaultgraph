"""Relationship explanation: the pure parts of paths.py, and the paths settings."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vaultgraph.config import PathsConfig
from vaultgraph.features.common import NoteRef
from vaultgraph.features.edges import frontmatter_fields
from vaultgraph.features.relationship import build_path, edge_types, rank_paths

NOTES = {p: NoteRef(path=p, title=p.split("/")[-1][:-3]) for p in ("E/A.md", "E/B.md", "E/C.md", "R/D.md")}


def edge(source, target, type_="LINKS_TO", **kw):
    return {"source": source, "target": target, "type": type_, "evidence": kw.get("evidence"),
            "sections": kw.get("sections", [])}


def edges_of(*rows):
    out: dict[frozenset[str], list[dict]] = {}
    for r in rows:
        out.setdefault(frozenset((r["source"], r["target"])), []).append(r)
    return out


def test_edge_types_are_links_the_vocabulary_and_frontmatter_edges(settings):
    types = edge_types(settings)
    assert types[0] == "LINKS_TO"
    assert {"BELONG_TO", "CONTRIBUTE_TO", "AUTHORED_BY", "INVOLVES"} <= set(types)
    assert "PART_OF" not in types and len(types) == len(set(types))


def test_a_step_against_its_edge_is_backward(settings):
    edges = edges_of(edge("E/A.md", "E/B.md", sections=["Notes"]), edge("E/C.md", "E/B.md", sections=["Context"]))
    path = build_path(["E/A.md", "E/B.md", "E/C.md"], edges, NOTES, frontmatter_fields(settings))
    first, second = path.steps
    assert (first.source.path, first.target.path) == ("E/A.md", "E/B.md")
    assert [(e.relation, e.forward, e.sections) for e in first.edges] == [("links-to", True, ["Notes"])]
    assert [(e.relation, e.forward, e.sections) for e in second.edges] == [("links-to", False, ["Context"])]
    assert path.typed_steps == 0 and [n.path for n in path.notes] == ["E/A.md", "E/B.md", "E/C.md"]


def test_a_typed_relation_hides_its_links_to_but_not_a_link_the_other_way(settings):
    line = "(belong-to:: [[B]])"
    edges = edges_of(
        edge("E/A.md", "E/B.md", "BELONG_TO", evidence=line),
        edge("E/A.md", "E/B.md", sections=["Notes"]),
        edge("E/B.md", "E/A.md", sections=["Notes"]),
    )
    path = build_path(["E/A.md", "E/B.md"], edges, NOTES, frontmatter_fields(settings))
    assert [(e.relation, e.forward, e.evidence) for e in path.steps[0].edges] == [
        ("belong-to", True, line), ("links-to", False, None),
    ]
    assert path.typed_steps == 1


def test_a_step_lists_every_typed_relation_and_a_frontmatter_field(settings):
    edges = edges_of(
        edge("E/A.md", "E/B.md", "BELONG_TO", evidence="b"),
        edge("E/A.md", "E/B.md", "CONTRIBUTE_TO", evidence="c"),
        edge("E/B.md", "R/D.md", "AUTHORED_BY"),
        edge("E/B.md", "R/D.md", sections=["frontmatter: author"]),
    )
    path = build_path(["E/A.md", "E/B.md", "R/D.md"], edges, NOTES, frontmatter_fields(settings))
    assert [e.relation for e in path.steps[0].edges] == ["belong-to", "contribute-to"]
    assert [(e.relation, e.field) for e in path.steps[1].edges] == [("authored-by", "author")]
    assert path.typed_steps == 2


def test_rank_paths_prefers_typed_steps_then_paths_and_counts_the_rest(settings):
    fields = frontmatter_fields(settings)
    plain = edges_of(edge("E/A.md", "E/B.md"), edge("E/B.md", "R/D.md"), edge("E/A.md", "E/C.md"),
                     edge("E/C.md", "R/D.md", "SUPPORT"))
    via_b = build_path(["E/A.md", "E/B.md", "R/D.md"], plain, NOTES, fields)
    via_c = build_path(["E/A.md", "E/C.md", "R/D.md"], plain, NOTES, fields)
    kept, more = rank_paths([via_b, via_c], 5)
    assert [p.notes[1].path for p in kept] == ["E/C.md", "E/B.md"] and more == 0
    plain_c = build_path(["E/A.md", "E/C.md", "R/D.md"], edges_of(edge("E/A.md", "E/C.md"), edge("E/C.md", "R/D.md")),
                         NOTES, fields)
    kept, more = rank_paths([plain_c, via_b], 1)
    assert [p.notes[1].path for p in kept] == ["E/B.md"] and more == 1  # equal typed steps: by path


def test_paths_settings_check_the_query_bound():
    assert PathsConfig().max_hops == 6
    with pytest.raises(ValidationError, match="queries/relationship"):
        PathsConfig(search_hops=10)
    with pytest.raises(ValidationError, match="can't exceed"):
        PathsConfig(max_hops=13)
