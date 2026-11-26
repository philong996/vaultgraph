"""Sync entries -> load rows (no Neo4j)."""

from vaultgraph.graph import rows
from vaultgraph.models.domain import (
    NOTE_CLASSES,
    EvergreenNote,
    FrontmatterLink,
    Link,
    NoteEntry,
    ParsedNote,
    TypedRelation,
)

BOOK = "Literature/The Home Garden - Mai Le and Sam Ortiz.md"


def evergreen(path="Evergreen/A.md", **kw):
    return EvergreenNote(path=path, title="A", title_key="a", is_empty=False, word_count=1, body_hash="h", **kw)


def link(dst, section="Notes", resolution="note"):
    return Link(target=dst, section=section, resolution=resolution, resolved_path=dst)


def test_node_props_cover_every_entity_with_nulls():
    expected = {f for cls in NOTE_CLASSES.values() for f in cls.model_fields} - {"label", "path"}
    assert set(rows.NODE_PROPS) == expected
    row = rows.node_row(evergreen())
    assert (row["path"], row["label"]) == ("Evergreen/A.md", "Evergreen")
    assert set(row["props"]) == expected
    # Literature-only properties are null, so `SET n += props` removes them after a retag.
    assert row["props"]["source_url"] is None and row["props"]["years"] is None


def test_upsert_query_removes_every_entity_label():
    from vaultgraph.graph.client import load_query
    q = load_query("load/upsert_notes")
    assert "REMOVE n:" + ":".join(NOTE_CLASSES) in q


def test_links_are_counted_with_sections_in_reading_order():
    rec = ParsedNote(node=evergreen(), links=[
        link("Evergreen/B.md", "Notes > Intro"), link("Evergreen/B.md", "Notes"),
        link("Evergreen/B.md", "Notes > Intro"), link("Evergreen/C.md"),
    ])
    out = {(r["type"], r["dst"]): r["props"] for r in rows.edge_rows(rec)}
    assert out == {
        ("LINKS_TO", "Evergreen/B.md"): {"count": 3, "sections": ["Notes > Intro", "Notes"]},
        ("LINKS_TO", "Evergreen/C.md"): {"count": 1, "sections": ["Notes"]},
    }


def test_skips_unresolved_dropped_and_self_links():
    rec = ParsedNote(node=evergreen(), links=[
        link("Evergreen/A.md"),  # itself, by title
        Link(target="", section="Notes", resolution="self", resolved_path="Evergreen/A.md"),
        Link(target="Missing", section="Notes", resolution="unresolved"),
        link("Utilities/x.png", resolution="dropped_non_note"),
    ], frontmatter_links=[
        FrontmatterLink(field="author", rel="AUTHORED_BY", target="A", resolution="note", resolved_path="Evergreen/A.md"),
    ])
    assert rows.edge_rows(rec) == []


def test_typed_relation_gives_its_type_and_links_to_keeps_first_evidence():
    rel = lambda ev: TypedRelation(key="belong-to", type="BELONG_TO", target="B", evidence=ev, section="Notes",
                                   resolution="note", resolved_path="Evergreen/B.md")
    rec = ParsedNote(node=evergreen(), links=[link("Evergreen/B.md"), link("Evergreen/B.md")],
                     typed_relations=[rel("first"), rel("second")])
    out = {r["type"]: r["props"] for r in rows.edge_rows(rec)}
    assert out == {
        "LINKS_TO": {"count": 2, "sections": ["Notes"]},
        "BELONG_TO": {"evidence": "first", "source": "user"},
    }


def test_frontmatter_link_gives_links_to_and_its_type():
    fm = FrontmatterLink(field="author", rel="AUTHORED_BY", target="Ada", resolution="note", resolved_path="Reference/Ada.md")
    rec = ParsedNote(node=evergreen(), frontmatter_links=[fm, fm], links=[link("Reference/Ada.md", "Summary")])
    out = {r["type"]: r["props"] for r in rows.edge_rows(rec)}
    assert out == {
        # Frontmatter comes first in the file, so its section comes first.
        "LINKS_TO": {"count": 3, "sections": ["frontmatter: author", "Summary"]},
        "AUTHORED_BY": {},
    }


def test_plan_follows_the_entry_table():
    n = lambda p: ParsedNote(node=evergreen(p), links=[link("Evergreen/Z.md")])
    entries = [
        NoteEntry(status="new", rebuild=True, path="Evergreen/new.md", note=n("Evergreen/new.md")),
        NoteEntry(status="unchanged", rebuild=True, path="Evergreen/aff.md", note=n("Evergreen/aff.md")),
        NoteEntry(status="unchanged", rebuild=False, path="Evergreen/touch.md", note=n("Evergreen/touch.md")),
        NoteEntry(status="unchanged", path="Evergreen/skip.md"),
        NoteEntry(status="removed", path="Evergreen/gone.md"),
    ]
    p = rows.plan(entries)
    assert p.delete == ["Evergreen/gone.md"]
    assert [r["path"] for r in p.nodes] == ["Evergreen/new.md", "Evergreen/aff.md", "Evergreen/touch.md"]
    assert p.rebuild == ["Evergreen/new.md", "Evergreen/aff.md"]
    assert [e["src"] for e in p.edges] == ["Evergreen/new.md", "Evergreen/aff.md"]
    assert rows.plan([NoteEntry(status="unchanged", path="Evergreen/skip.md")]).empty


def test_fixture_book_rows(records):
    out = {(r["type"], r["dst"].rsplit("/", 1)[-1]) for r in rows.edge_rows(records[BOOK])}
    assert ("HAS_CHAPTER", "The Home Garden - Mai Le and Sam Ortiz - Chapter 2 Soil Preparation.md") in out
    assert ("LINKS_TO", "The Home Garden - Mai Le and Sam Ortiz - Chapter 2 Soil Preparation.md") in out
    assert {t for t, _ in out} <= {"LINKS_TO", "HAS_CHAPTER", "AUTHORED_BY"}
