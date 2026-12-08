"""Parser behaviour on the fixture notes, one edge case per test."""

import pytest
from pydantic import ValidationError

from vaultgraph.config import FrontmatterEdge, ParserConfig, RelationsConfig
from vaultgraph.models.domain import EvergreenNote, LiteratureNote, NoteBase, ReferenceNote
from vaultgraph.vault.parser import parse_note

BOOK_TITLE = "The Home Garden - Mai Le and Sam Ortiz"
BOOK = f"Literature/{BOOK_TITLE}.md"
CH2 = f"Literature/{BOOK_TITLE} - Chapter 2 Soil Preparation.md"
CH3 = f"Literature/{BOOK_TITLE} - Chapter 3 Watering.md"
SYN = "Evergreen/Synthetic - Parser edge cases.md"


def all_text(rec):
    return "\n".join(s.text for s in rec.sections)


def rels(rec):
    return [(r.key, r.target) for r in rec.typed_relations]


def test_typed_relation_without_space(records):
    rec = records["Evergreen/Photosynthesis.md"]
    assert rels(rec) == [("belong-to", "Plant Biology")]
    assert rec.typed_relations[0].type == "BELONG_TO"
    assert rec.typed_relations[0].evidence.startswith("It is a process of (belong-to::[[Plant Biology]])")
    # The relation's link also counts as a plain link.
    assert "Plant Biology" in [lk.target for lk in rec.links]


def test_several_relations_on_one_line_and_alias_link(records):
    rec = records["Evergreen/Crop rotation.md"]
    assert rels(rec) == [
        ("lead-to", "Soil Fertility"),
        ("lead-to", "Pest Control"),
        ("supports", "Sustainable Farming"),
    ]
    assert rec.typed_relations[2].display == "sustainable farming practice"


def test_two_relation_keys_on_one_line_and_fields_in_inline_code(records):
    rec = records["Evergreen/Mind mapping.md"]
    assert rels(rec) == [("supports", "Brainstorming"), ("contribute-to", "Visual thinking")]
    assert "`belong-to`" in all_text(rec)  # inline code is kept as text, not parsed


def test_vietnamese_title_and_stray_text_before_created(records):
    rec = records["Evergreen/Cà phê phin - Phin coffee.md"]
    assert rec.node.title == "Cà phê phin - Phin coffee"
    assert rec.node.title_key == "cà phê phin - phin coffee"
    assert rec.node.aliases == ["phin coffee", "Phin"]
    assert (rec.node.label, rec.node.subtype) == ("Evergreen", "concept")
    # "xyzCreated: `= ...`" is dropped with the inline query; no preamble left.
    assert [s.section for s in rec.sections] == ["Notes"]
    assert "Created" not in all_text(rec) and "xyz" not in all_text(rec)
    assert "Hạt cà phê - Coffee bean" in [lk.target for lk in rec.links]
    assert rec.links[[lk.target for lk in rec.links].index("Pha chế")].display == "cách pha"


def test_activities_section_and_datacore_are_stripped(records):
    rec = records["Evergreen/Photosynthesis.md"]
    text = all_text(rec)
    assert "datacorejsx" not in text and "MaterialActivityView" not in text
    assert "Time Dashboard" not in text and "Developing notes" not in text


def test_tasks_and_task_fields_are_stripped(records):
    rec = records["Evergreen/Scientific method.md"]
    text = all_text(rec)
    assert "[area::" not in text and "#task" not in text
    assert "Add an example experiment" not in text  # task line inside # Notes
    assert "Form a [[Hypothesis]]" in text
    assert ("contribute-to", "Critical Thinking") in rels(rec)
    assert "area" not in rec.unknown_fields


def test_block_ids_are_stripped(records):
    rec = records["Evergreen/Moon phases.md"]
    assert "There are 8 moon phases" in all_text(rec)
    assert "^a1b2c3" not in all_text(rec)
    assert "^k9x2q" not in all_text(records[CH2])


def test_unkept_sections_and_empty_template_sections(records):
    rec = records["Evergreen/Solar System.md"]
    # "# Visual" and "# MOC" are not kept, "# Note" is kept.
    assert [s.section for s in rec.sections] == ["Note"]
    assert "excalidraw" not in all_text(rec)
    assert rec.links == []
    assert (rec.node.label, rec.node.subtype) == ("Evergreen", "model")


def test_empty_note(records):
    rec = records["Literature/Zero Waste Kitchen Tips.md"]
    assert rec.node.is_empty and rec.sections == [] and rec.node.word_count == 0
    assert (rec.node.label, rec.node.subtype) == ("Literature", "article")
    assert rec.frontmatter["source"].startswith("https://")


def test_note_without_frontmatter_or_headings(records):
    rec = records["Evergreen/Bốn mùa trong năm.md"]
    assert rec.frontmatter == {} and rec.node.tags == []
    assert (rec.node.label, rec.node.subtype) == ("Evergreen", None)  # folder fallback
    assert [s.heading_path for s in rec.sections] == [""]
    assert rec.sections[0].text.startswith("Mùa xuân")
    assert not rec.node.is_empty


def test_preamble_with_code_and_links(records):
    rec = records["Artifact/Vim motions.md"]
    assert [s.heading_path for s in rec.sections] == [""]
    assert "gg  # top of file" in all_text(rec)  # "#" inside code is not a heading
    assert [lk.target for lk in rec.links] == ["Text Objects"]


def test_embeds_with_heading_and_block(records):
    rec = records["Evergreen/Recipe note.md"]
    emb = [lk for lk in rec.links if lk.is_embed]
    assert [(e.target, e.subpath, e.display) for e in emb] == [("Kitchen stations", "Notes", "no-heading")]
    bamboo = records["Evergreen/Cây tre - bending without breaking.md"]
    emb = [lk for lk in bamboo.links if lk.is_embed]
    assert [(e.target, e.subpath) for e in emb] == [("Ca dao collection", "^12")]
    assert emb[0].resolution == "note"
    assert bamboo.node.subtype == "concept" and bamboo.subtype_path == "concept/analogy"


def test_same_note_block_links(records):
    rec = records["Literature/Sổ Tay Làm Vườn - Mai Le.md"]
    self_links = [lk for lk in rec.links if lk.target == ""]
    assert len(self_links) == 3 and all(lk.resolution == "self" for lk in self_links)
    assert "" not in rec.node.unresolved_targets
    assert [s.heading_path for s in rec.sections] == [
        "Summary > Overview", "Summary > Analytics and Evaluation", "Content",
    ]
    # Block IDs at line ends are stripped; links to them ([[#^pur-1]]) stay.
    assert "tại nhà. ^pur-1" not in all_text(rec) and "hữu cơ ^cpt-1" not in all_text(rec)
    assert "[[#^pur-1]]" in all_text(rec)
    assert [f.target for f in rec.frontmatter_links] == ["Mai Le"]


def test_book_with_chapters(records):
    book = records[BOOK]
    assert book.node.source_title == "The Home Garden - Growing Food\r in Small Spaces"
    assert book.node.published_year == 2021
    # has_chapter is an ordinary typed relation from the vocabulary.
    chapters = book.typed_relations
    assert [(r.key, r.type) for r in chapters] == [("has-chapter", "HAS_CHAPTER")] * 4
    assert chapters[1].target.endswith("Chapter 2 Soil Preparation")
    assert chapters[1].resolution == "note"
    # Chapters 1 and 8 are not in the fixture vault: notes that don't exist yet.
    assert chapters[0].resolution == "unresolved"
    assert chapters[3].resolution == "unresolved"
    assert len([lk for lk in book.links if "Chapter" in lk.target]) == 4
    assert [f.target for f in book.frontmatter_links] == ["Mai Le", "Sam Ortiz"]
    # "# Content " with a trailing space is still the Content section.
    assert "Content" in [s.section for s in book.sections]


def test_chapter_sections(records):
    assert (records[CH2].node.subtype, records[CH3].node.subtype) == ("chapter", "chapter")
    # The empty "## Overview" in chapter 2 yields no section.
    assert [s.heading_path for s in records[CH2].sections] == ["Content"]


def test_event_frontmatter_links(records):
    rec = records["Reference/2019 - Mở quán cà phê.md"]
    assert (rec.node.label, rec.node.subtype) == ("Reference", "event")
    fl = {(f.field, f.rel, f.target): f.resolution for f in rec.frontmatter_links}
    assert fl == {("people", "INVOLVES", "Ada Tran"): "note"}  # `years` is a property, not an edge
    assert isinstance(rec.node, ReferenceNote)
    assert (rec.node.date, rec.node.change_type, rec.node.scale, rec.node.years) == (
        "2019-06", "milestone", "moderate", [2019],
    )
    assert rec.unknown_frontmatter == []
    assert rec.node.unresolved_targets == ["2018 - học pha chế"]


def test_literature_properties(records):
    rec = records["Literature/Zero Waste Kitchen Tips.md"]
    assert rec.node.source_url == "https://example.com/zero-waste-kitchen"
    assert rec.node.source_title == "Zero Waste Kitchen Tips"


def test_entity_properties_and_unknown_frontmatter():
    p, r = ParserConfig(), RelationsConfig()
    art = parse_note(
        "Artifact/P.md",
        "---\ntags: [artifact/project]\nactive: 'yes'\nyears: ['[[2021]]', 2022, '[[soon]]']\nmood: ok\n---\n# Context\n- x\n",
        p, r,
    )
    assert (art.node.active, art.node.years) == (True, [2021, 2022])
    assert art.unknown_frontmatter == ["mood"]
    assert any(e.startswith("years: not a year") for e in art.parse_errors)

    ev = parse_note("Evergreen/E.md", "---\ntags: [evergreen/concept]\nsource: x\n---\n# Notes\n- (has_chapter:: [[C]])\n", p, r)
    assert type(ev.node) is EvergreenNote
    assert set(ev.node.model_dump()) == set(NoteBase.model_fields) | {"label"}
    assert ev.unknown_frontmatter == ["source"]  # Literature-only field on an Evergreen note
    assert ev.unknown_fields == ["has-chapter"]  # not in this (empty) vocabulary, so no edge
    assert ev.parse_errors == []


def test_project_properties(records):
    rec = records["Artifact/Community garden project.md"]
    assert (rec.node.active, rec.node.years) == (True, [2019])


def test_kept_code_blocks_stay_in_text(records):
    rec = records["Artifact/git aliases.md"]
    assert (rec.node.label, rec.node.subtype) == ("Artifact", "code-snippet")
    assert "git config --global alias.st status" in all_text(rec)


def test_project_sections(records):
    rec = records["Artifact/Community garden project.md"]
    assert (rec.node.label, rec.node.subtype) == ("Artifact", "project")
    assert [s.section for s in rec.sections] == ["Context", "Learnings"]
    assert "Buy wood" not in all_text(rec) and "ProjectActivityView" not in all_text(rec)
    assert [(lk.target, lk.resolution) for lk in rec.links] == [("Evergreen/Fermentation", "note")]


def test_synthetic_edge_cases(records):
    rec = records[SYN]
    text = all_text(rec)
    assert rec.node.aliases == ["edge cases"]
    assert rec.node.tags == ["evergreen/method", "other-tag"]
    assert (rec.node.label, rec.node.subtype) == ("Evergreen", "method")
    for gone in ("stray text", "templater", "Visual", "[area::", "[effort::", "Task Target",
                 "$=", "LIST FROM", "Activity Link", "datacorejsx", "^own-block"):
        assert gone not in text, gone
    assert "# not a heading" in text  # code fence kept, not treated as a heading
    assert [s.heading_path for s in rec.sections] == ["Notes", "Notes > Details"]

    targets = [lk.target for lk in rec.links]
    assert "Not A Link" not in targets and "Not A Link Either" not in targets
    assert "Photosynthesis" in targets  # from [[Photosynthesis.md|photosynthesis]]
    assert "Recipe note" in targets  # from a table with \|

    assert rels(rec) == [
        ("supports", "Crop rotation"),
        ("supports", "Photosynthesis"),
        ("belong-to", "Kitchen stations"),  # full-line field
    ]
    assert rec.unknown_fields == ["inspired-by"]
    # `author` only makes :AUTHORED_BY on Literature notes; here it is unknown frontmatter.
    assert rec.frontmatter_links == []
    assert rec.unknown_frontmatter == ["author"]


def test_node_has_entity_label_and_shared_note_properties(records):
    book = records[BOOK].node
    assert isinstance(book, LiteratureNote) and book.label == "Literature"
    assert book.path == BOOK and book.title == BOOK_TITLE
    assert [(f.field, f.rel) for f in records[BOOK].frontmatter_links] == [
        ("author", "AUTHORED_BY"), ("author", "AUTHORED_BY"),
    ]
    # Parse output stays off the node.
    dumped = book.model_dump()
    for name in ("sections", "links", "frontmatter", "parse_errors", "subtype_path"):
        assert name not in dumped


def test_subtype_only_fields_are_unknown_on_other_subtypes(settings):
    p, r = ParserConfig(), settings.relations
    fm = "date: 2020\npeople: '[[Ada]]'\nyears: ['[[2020]]']"
    tool = parse_note("Reference/T.md", f"---\ntags: [reference/tool]\n{fm}\n---\n# Notes\n- x\n", p, r)
    assert (tool.node.date, tool.node.years, tool.frontmatter_links) == (None, [], [])
    assert tool.unknown_frontmatter == ["date", "people", "years"]
    # No subtype tag: nothing to check against, so the fields are read.
    bare = parse_note("Reference/B.md", f"---\n{fm}\n---\n# Notes\n- x\n", p, r)
    assert (bare.node.date, bare.node.years) == ("2020", [2020])
    assert [(f.rel, f.target) for f in bare.frontmatter_links] == [("INVOLVES", "Ada")]
    sol = parse_note("Artifact/S.md", "---\ntags: [artifact/solution]\nactive: true\n---\n# Context\n- x\n", p, r)
    assert sol.node.active is None and sol.unknown_frontmatter == ["active"]


def test_people_properties():
    p, r = ParserConfig(), RelationsConfig()
    fm = "occupation: [philosopher, ' writer ', '']\nyear_of_birth: -600\nyear_of_death: '[[1900]]'"
    rec = parse_note("Reference/P.md", f"---\ntags: [reference/people]\n{fm}\n---\n# Notes\n- x\n", p, r)
    assert (rec.node.occupation, rec.node.year_of_birth, rec.node.year_of_death) == (["philosopher", "writer"], -600, 1900)
    assert rec.unknown_frontmatter == [] and rec.parse_errors == []
    one = parse_note("Reference/O.md", "---\ntags: [reference/people]\noccupation: monk\nyear_of_birth: soon\n---\n# Notes\n- x\n", p, r)
    assert (one.node.occupation, one.node.year_of_birth) == (["monk"], None)
    assert "year_of_birth: not a year: 'soon'" in one.parse_errors
    # People fields on an event, and event fields on a person, are not read.
    ev = parse_note("Reference/E.md", f"---\ntags: [reference/event]\n{fm}\n---\n# Notes\n- x\n", p, r)
    assert (ev.node.occupation, ev.node.year_of_birth) == ([], None)
    assert ev.unknown_frontmatter == ["occupation", "year_of_birth", "year_of_death"]
    person = parse_note("Reference/Q.md", "---\ntags: [reference/people]\ndate: 2020\n---\n# Notes\n- x\n", p, r)
    assert person.node.date is None and person.unknown_frontmatter == ["date"]


def test_frontmatter_edges_come_from_config():
    p = ParserConfig()
    text = "---\ntags: [artifact/project]\nteam: ['[[Ada]]', '[[Bo]]']\n---\n# Context\n- x\n"
    # Not configured: an unknown field, no edges.
    plain = parse_note("Artifact/P.md", text, p, RelationsConfig())
    assert plain.frontmatter_links == [] and plain.unknown_frontmatter == ["team"]
    # Configured: read as edges of the configured type.
    r = RelationsConfig(frontmatter_edges=[FrontmatterEdge(entity="Artifact", field="team", type="HAS_MEMBER")])
    rec = parse_note("Artifact/P.md", text, p, r)
    assert [(f.field, f.rel, f.target) for f in rec.frontmatter_links] == [
        ("team", "HAS_MEMBER", "Ada"), ("team", "HAS_MEMBER", "Bo"),
    ]
    assert rec.unknown_frontmatter == []


@pytest.mark.parametrize("edges, vocabulary", [
    ([{"entity": "Artifact", "field": "team", "type": "has-member"}], []),  # not UPPER_SNAKE_CASE
    ([{"entity": "Artifact", "field": "team", "type": "LINKS_TO"}], []),  # built-in type
    ([{"entity": "Artifact", "field": "team", "type": "BELONG_TO"}], ["belong-to"]),  # vocabulary type
    ([{"entity": "Artifact", "field": "team", "type": "A"}, {"entity": "Artifact", "field": "team", "type": "B"}], []),
    ([{"entity": "Project", "field": "team", "type": "A"}], []),  # not a note entity
])
def test_frontmatter_edge_config_is_validated(edges, vocabulary):
    with pytest.raises(ValidationError):
        RelationsConfig(vocabulary=vocabulary, frontmatter_edges=edges)


def test_evergreen_without_subtype_is_reported(records):
    rec = records["Evergreen/Bốn mùa trong năm.md"]
    assert any(e.startswith("subtype:") for e in rec.parse_errors)


def test_body_hash_ignores_title_and_dashboards_but_tracks_content():
    p, r = ParserConfig(), RelationsConfig(vocabulary=["belong-to"])
    base = "---\ntags: [evergreen/concept]\n---\n# Notes\n- body\n# Activities\n```datacorejsx\nA\n```\n"
    a = parse_note("Evergreen/A.md", base, p, r)
    b = parse_note("Evergreen/B.md", base.replace("datacorejsx\nA", "datacorejsx\nB"), p, r)
    c = parse_note("Evergreen/A.md", base.replace("- body", "- body changed"), p, r)
    d = parse_note("Evergreen/A.md", base.replace("concept", "model"), p, r)
    assert a.node.body_hash == b.node.body_hash
    assert len({a.node.body_hash, c.node.body_hash, d.node.body_hash}) == 3


def test_bad_yaml_is_reported_not_raised():
    p, r = ParserConfig(), RelationsConfig()
    rec = parse_note("Evergreen/Bad.md", "---\ntags: [unclosed\n---\n# Notes\n- text [[X]]\n", p, r)
    assert rec.parse_errors and rec.frontmatter == {}
    assert [lk.target for lk in rec.links] == ["X"]


def test_crlf_and_bom():
    p, r = ParserConfig(), RelationsConfig(vocabulary=["belong-to"])
    rec = parse_note("Evergreen/W.md", "﻿---\r\ntags: [evergreen/concept]\r\n---\r\n# Notes\r\n- (belong-to:: [[Y]])\r\n", p, r)
    assert rec.node.subtype == "concept"
    assert [(t.key, t.target) for t in rec.typed_relations] == [("belong-to", "Y")]
