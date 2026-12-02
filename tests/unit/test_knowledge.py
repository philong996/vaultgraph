"""Knowledge features and knowledge.md, without Neo4j."""

from datetime import datetime, timezone

from typer.testing import CliRunner

from vaultgraph.analytics.hubs import GDS_MISSING, Hubs
from vaultgraph.reports import knowledge
from vaultgraph.reports.knowledge import (
    Knowledge,
    build_hierarchy,
    find_cycles,
    suggestion,
)


def e(child, parent, relation="BELONG_TO"):
    return {"child": f"Evergreen/{child}.md", "relation": relation, "parent": f"Evergreen/{parent}.md"}


def tree_paths(node, depth=0):
    out = [("  " * depth) + node.path.rsplit("/", 1)[-1][:-3] + (f" ({node.relation})" if node.relation else "")]
    for c in node.children:
        out += tree_paths(c, depth + 1)
    return out


# --- Hierarchy --------------------------------------------------------------------


def test_trees_from_several_roots():
    h = build_hierarchy([e("Mid", "Root"), e("Leaf", "Mid"), e("Inst", "Mid", "INSTANCE_OF"), e("X", "Other")])
    assert [tree_paths(r) for r in h.roots] == [
        ["Other", "  X (BELONG_TO)"],
        ["Root", "  Mid (BELONG_TO)", "    Inst (INSTANCE_OF)", "    Leaf (BELONG_TO)"],
    ]
    assert h.cycles == [] and h.several_parents == {}


def test_several_parents_counts_belong_to_only():
    h = build_hierarchy([e("A", "P1"), e("A", "P2"), e("B", "P1"), e("B", "Class", "INSTANCE_OF")])
    assert h.several_parents == {"Evergreen/A.md": ["Evergreen/P1.md", "Evergreen/P2.md"]}
    # A note under two parents appears in both trees.
    assert sum("A (BELONG_TO)" in line for r in h.roots for line in tree_paths(r)) == 2


def test_cycles_are_found_once_and_never_loop():
    edges = [e("A", "B"), e("B", "C"), e("C", "A"), e("D", "D"), e("A", "Root")]
    assert find_cycles(edges) == [
        ["Evergreen/A.md", "Evergreen/B.md", "Evergreen/C.md"],
        ["Evergreen/D.md"],
    ]
    h = build_hierarchy(edges)
    # Root -> A -> C -> B, then B -> A would repeat: the walk stops there.
    assert [tree_paths(r) for r in h.roots] == [["Root", "  A (BELONG_TO)", "    C (BELONG_TO)", "      B (BELONG_TO)"]]


def test_depth_is_capped():
    chain = [e(f"N{i + 1}", f"N{i}") for i in range(15)]
    lines = tree_paths(build_hierarchy(chain).roots[0])
    assert len(lines) == knowledge.MAX_DEPTH


# --- Rules -----------------------------------------------------------------------


def test_suggestion_uses_the_title_of_c():
    assert suggestion("belong_chain", "Evergreen/Plant Biology.md") == "(belong-to:: [[Plant Biology]])"
    assert suggestion("lead_chain", "Evergreen/Vô Minh - Avijja.md") == "(lead-to:: [[Vô Minh - Avijja]])"


# --- The file ------------------------------------------------------------------


def sample(**kw) -> Knowledge:
    base = dict(
        vault="/v",
        last_synced_at=datetime(2026, 11, 26, 8, 20, tzinfo=timezone.utc),
        most_wanted=[{"target": "cal newport", "notes": 2, "sources": ["Literature/Deep Work.md", "Literature/B.md"]}],
        orphans=[
            {"path": "Evergreen/Lonely.md", "label": "Evergreen", "subtype": "concept", "words": 40, "empty": False},
            {"path": "Evergreen/Stub.md", "label": "Evergreen", "subtype": "concept", "words": 0, "empty": True},
        ],
        reading_gap=[
            {"path": "Literature/Read.md", "subtype": "article", "status": "captured", "words": 300, "empty": False},
            {"path": "Literature/Later.md", "subtype": "video", "status": "captured", "words": 0, "empty": True},
        ],
        open_questions=[{"path": "Evergreen/Why.md", "links": 3, "words": 12}],
        hubs=Hubs([{"rank": 1, "path": "Evergreen/Data Architecture.md", "label": "Evergreen", "score": 5.34567,
                    "in_links": 31, "reach_2": 36, "reach_3": 36}]),
        hierarchy=build_hierarchy([e("Mid", "Root"), e("A", "P1"), e("A", "P2")]),
        rules={"belong_chain": [{"a": "Evergreen/Leaf.md", "b": "Evergreen/Mid.md", "c": "Evergreen/Plant Biology.md",
                                 "suggest": suggestion("belong_chain", "Evergreen/Plant Biology.md")}]},
    )
    base.update(kw)
    return Knowledge(**base)


def test_sections_are_in_order_with_summary_links():
    text = knowledge.render(sample(), now=datetime(2026, 11, 26, 9, 0, tzinfo=timezone.utc))
    assert text.startswith("# Knowledge\n")
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings == ["## Summary", "## Most-wanted notes", "## Orphans", "## Reading gap",
                        "## Open questions", "## Hub notes", "## Hierarchy", "## Rule candidates"]
    assert "- Last sync: 2026-11-26 08:20 UTC" in text
    assert "- [Orphans](#orphans): 2 (1 empty)" in text
    assert "- [Most-wanted notes](#most-wanted-notes): 1" in text
    assert "- [Hierarchy](#hierarchy): 3 edges, 3 roots, 1 problems" in text


def test_file_names_without_folders():
    text = knowledge.render(sample())
    assert "Literature/Deep Work.md" not in text and "  - Deep Work.md" in text
    assert "| Data Architecture.md |" in text and "| 5.346 |" in text


def test_content_in_tables_and_empty_notes_listed_after():
    text = knowledge.render(sample())
    assert "| Lonely.md | Evergreen | concept | 40 |" in text
    assert "### Empty orphans (1)\n\n- Stub.md" in text
    assert "| Read.md | article | captured | 300 |" in text
    assert "### Not started (1)\n\n- Later.md" in text


def test_hierarchy_and_rules_sections():
    text = knowledge.render(sample())
    assert "- Several parents: A.md belongs to P1.md, P2.md" in text
    assert "- Root.md\n  - Mid.md (belong-to)" in text
    assert "| Leaf.md | Mid.md | `(belong-to:: [[Plant Biology]])` |" in text
    assert "### Causes chain (0)" in text


def test_missing_gds_is_reported_in_the_file():
    text = knowledge.render(sample(hubs=Hubs(error=GDS_MISSING)))
    assert f"## Hub notes\n\n{GDS_MISSING}." in text
    assert f"- [Hub notes](#hub-notes): {GDS_MISSING}" in text


def test_command_writes_knowledge_md_and_exits_0_without_gds(monkeypatch, tmp_path, fake_graph_client):
    from vaultgraph import cli

    written = []
    monkeypatch.setattr(knowledge, "collect", lambda client, settings: sample(hubs=Hubs(error=GDS_MISSING)))
    monkeypatch.setattr(knowledge, "write", lambda result, path: written.append(path) or path)
    monkeypatch.setenv("VAULTGRAPH_VAULT_PATH", str(tmp_path))
    result = CliRunner().invoke(cli.app, ["knowledge"])
    assert result.exit_code == 0, result.output
    assert [p.name for p in written] == ["knowledge.md"]
    assert "Wrote" in result.output

