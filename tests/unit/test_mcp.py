"""The MCP server's pure parts, without Neo4j: note references, paging, excerpts, error
messages, paths as steps, compact results, the edge filters, and the read-only client."""

from __future__ import annotations

import json

import pytest
from neo4j.exceptions import ServiceUnavailable

from vaultgraph.config import McpConfig, Neo4jSettings
from vaultgraph.features.edges import edge_list
from vaultgraph.features.search import NoIndex
from vaultgraph.graph.client import GraphClient, ReadOnly
from vaultgraph.mcp import server
from vaultgraph.features.find import AmbiguousNote, NoteNotFound, match_ref
from vaultgraph.features import missing_links as ml
from vaultgraph.features.common import NoteRef
from vaultgraph.features.relationship import NotePath, PathExplanation, PathStep, StepEdge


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


# --- Results as the model reads them ---------------------------------------------------


def ref(name):
    return NoteRef(path=f"Evergreen/{name}.md", title=name, label="Evergreen")


def note_path(*steps):
    """A path from (source, target, [(type, relation, forward, evidence or sections)]) steps."""
    built = [PathStep(source=ref(a), target=ref(b), edges=[
        StepEdge(type=t, relation=r, forward=f, evidence=x if isinstance(x, str) else None,
                 sections=x if isinstance(x, list) else []) for t, r, f, x in edges]) for a, b, edges in steps]
    notes = [built[0].source] + [s.target for s in built]
    return NotePath(notes=notes, steps=built, typed_steps=sum(any(e.type != "LINKS_TO" for e in s.edges) for s in built))


LINK = ("LINKS_TO", "links-to", True, ["Notes"])
TYPED = ("BELONG_TO", "belong-to", True, "This belongs to (belong-to:: [[B]])")


def test_a_path_names_each_note_once_and_shows_the_typed_edge():
    p = server.path_of(note_path(("A", "B", [LINK, TYPED]), ("B", "C", [("LINKS_TO", "links-to", False, ["Notes", "See also"])])))
    assert [s.model_dump(by_alias=True) for s in p.steps] == [
        {"from": "Evergreen/A.md", "relation": "belong-to", "to": "Evergreen/B.md", "forward": True,
         "evidence": "This belongs to (belong-to:: [[B]])"},
        {"from": "Evergreen/B.md", "relation": "links-to", "to": "Evergreen/C.md", "forward": False,
         "evidence": "Notes; See also"},
    ]


def test_explain_path_keeps_a_few_paths_and_the_typed_one():
    typed = note_path(("A", "D", [TYPED]), ("D", "C", [TYPED]))
    plain = [note_path(("A", n, [LINK]), (n, "C", [LINK])) for n in "BEFG"]
    x = PathExplanation(a=ref("A"), b=ref("C"), hops=6, search_hops=12, distance=2, paths=plain + [typed],
                        more_paths=2, typed_path=None, a_linked=True, b_linked=True)
    e = server.explanation(x, 3)
    assert len(e.paths) == 3 and e.more_paths == 4
    assert [s.relation for s in e.typed_path.steps] == ["belong-to", "belong-to"]
    shown = server.explanation(x.model_copy(update={"paths": [typed] + plain}), 3)
    assert shown.typed_path is None  # already among the paths shown


def test_a_result_is_sent_as_compact_json():
    r = server.compact(server.Path(steps=[server.Step(from_="Evergreen/Không.md", relation="links-to",
                                                      to="Evergreen/B.md", forward=True)]))
    text = r.content[0].text
    assert text == '{"steps":[{"from":"Evergreen/Không.md","relation":"links-to","to":"Evergreen/B.md","forward":true,"evidence":null}]}'
    assert json.loads(text) == r.structured_content


# --- Feature functions the server calls ------------------------------------------------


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
