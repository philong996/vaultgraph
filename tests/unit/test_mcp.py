"""The MCP server's pure parts, without Neo4j: note references, paging, excerpts, error
messages, the hierarchy around a note, the edge filters, and the read-only client."""

from __future__ import annotations

import pytest
from neo4j.exceptions import ServiceUnavailable

from vaultgraph.config import McpConfig, Neo4jSettings
from vaultgraph.features.edges import edge_list
from vaultgraph.features.search import NoIndex
from vaultgraph.graph.client import GraphClient, ReadOnly
from vaultgraph.mcp import server
from vaultgraph.features.find import AmbiguousNote, NoteNotFound, match_ref
from vaultgraph.features.hierarchy import around, build_hierarchy
from vaultgraph.features import missing_links as ml


def row(path, aliases=(), in_links=0):
    title = path.rsplit("/", 1)[-1][:-3]
    return {"path": path, "title": title, "label": path.split("/")[0], "subtype": None, "aliases": list(aliases),
            "in_links": in_links}


ROWS = [
    row("Evergreen/Không.md"), row("Evergreen/Data Architecture.md", ["DA"], 9), row("Reference/Delta Lake.md"),
    row("Evergreen/Delta Lake.md"), row("Literature/Data Architecture - Complex.md"),
]


# --- Note references ----------------------------------------------------------------


@pytest.mark.parametrize("ref", [
    "Evergreen/Data Architecture.md", "Evergreen/Data Architecture", "data architecture", "DATA ARCHITECTURE",
    "da", "[[Data Architecture]]", "[[Data Architecture|the DA note]]", "  Data Architecture  ", "Data Architecture.md",
])
def test_a_note_by_path_title_or_alias(ref):
    assert match_ref(ROWS, ref).path == "Evergreen/Data Architecture.md"


def test_a_vietnamese_title_without_accents():
    assert match_ref(ROWS, "khong").path == "Evergreen/Không.md"
    assert match_ref(ROWS, "Evergreen/Không.md").path == "Evergreen/Không.md"


def test_the_same_title_in_two_folders_is_ambiguous():
    with pytest.raises(AmbiguousNote) as e:
        match_ref(ROWS, "Delta Lake")
    assert [n.path for n in e.value.candidates] == ["Evergreen/Delta Lake.md", "Reference/Delta Lake.md"]
    assert "Evergreen/Delta Lake.md; Reference/Delta Lake.md" in str(e.value)
    assert match_ref(ROWS, "Reference/Delta Lake").path == "Reference/Delta Lake.md"


def test_no_match_offers_the_closest_titles():
    with pytest.raises(NoteNotFound) as e:
        match_ref(ROWS, "data")
    assert [n.title for n in e.value.suggestions] == ["Data Architecture", "Data Architecture - Complex"]
    assert "Closest titles: Data Architecture (Evergreen/Data Architecture.md)" in str(e.value)
    with pytest.raises(NoteNotFound):
        match_ref(ROWS, "nothing like it")


# --- Paging and excerpts -------------------------------------------------------------


CFG = McpConfig(default_limit=3, max_limit=5)


def test_paging():
    rows = list(range(8))
    p = server.page(rows, None, 0, CFG)
    assert (p.items, p.total, p.offset, p.has_more) == ([0, 1, 2], 8, 0, True)
    assert server.page(rows, 100, 0, CFG).items == [0, 1, 2, 3, 4]  # capped at max_limit
    last = server.page(rows, 5, 5, CFG)
    assert (last.items, last.has_more) == ([5, 6, 7], False)
    past = server.page(rows, None, 20, CFG)
    assert (past.items, past.total, past.has_more) == ([], 8, False)


def test_excerpts_are_cut_at_a_word_and_marked():
    assert server.cut("short text", 20) == ("short text", False)
    text, was_cut = server.cut("one two three four five", 12)
    assert (text, was_cut) == ("one two…", True)
    assert len(server.cut("x" * 50, 10)[0]) == 11


def test_errors_say_what_to_do(settings):
    assert "make up" in server.message(ServiceUnavailable("down"), settings)
    assert server.message(ml.NoIndex("x"), settings) == server.NO_INDEX
    assert server.message(NoIndex("x"), settings) == server.NO_INDEX
    assert "--extra embed" in server.message(ImportError("torch"), settings)
    assert server.message(NoteNotFound("x", []), settings).startswith("no note is called")
    assert server.message(KeyError("bug"), settings) is None  # a bug is not dressed up as advice


# --- Feature functions the server calls ------------------------------------------------


def test_the_hierarchy_around_one_note():
    edges = [
        {"child": "a", "relation": "BELONG_TO", "parent": "r1"}, {"child": "b", "relation": "INSTANCE_OF", "parent": "a"},
        {"child": "c", "relation": "BELONG_TO", "parent": "r2"},
        {"child": "d", "relation": "BELONG_TO", "parent": "r1"}, {"child": "d", "relation": "BELONG_TO", "parent": "r2"},
    ]
    forest = build_hierarchy(edges)
    assert [r.path for r in around(forest).roots] == ["r1", "r2"]
    h = around(forest, "b")
    assert [r.path for r in h.roots] == ["r1"] and h.roots[0].children[0].children[0].relation == "instance-of"
    assert [(e.child, e.parent) for e in h.edges] == [("b", "a")]
    assert h.several_parents == []
    assert [p.path for p in around(forest, "r2").several_parents] == ["d"]


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def run_named(self, name, **params):
        return self.rows


def test_edge_filters(settings):
    def e(s, t, typ):
        return {"source": s, "source_label": None, "source_subtype": None, "type": typ, "target": t, "target_label": None,
                "target_subtype": None, "count": None, "sections": [], "evidence": None, "typed_pair": None}

    g = Rows([e("A", "B", "LINKS_TO"), e("A", "B", "BELONG_TO"), e("C", "A", "LINKS_TO"), e("C", "D", "LINKS_TO")])
    assert len(edge_list(g, settings)) == 4
    assert [(r.source, r.target) for r in edge_list(g, settings, note="A")] == [("A", "B"), ("A", "B"), ("C", "A")]
    assert [r.type for r in edge_list(g, settings, type="belong-to")] == ["BELONG_TO"]
    assert [r.type for r in edge_list(g, settings, note="A", kind="link")] == ["LINKS_TO", "LINKS_TO"]


def test_a_read_only_client_refuses_write():
    g = GraphClient(Neo4jSettings(_env_file=None, uri="bolt://127.0.0.1:1", password="x"), read_only=True)
    with pytest.raises(ReadOnly):
        g.write(lambda tx: None)
    g.close()
