"""Knowledge features, without Neo4j."""

from vaultgraph.reports import knowledge
from vaultgraph.reports.knowledge import build_hierarchy, find_cycles, suggestion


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


def test_contribute_to_builds_a_tree():
    h = build_hierarchy([e("Part", "Whole", "CONTRIBUTE_TO"), e("Whole", "Root")])
    assert [tree_paths(r) for r in h.roots] == [["Root", "  Whole (BELONG_TO)", "    Part (CONTRIBUTE_TO)"]]
    assert knowledge.tree(h.roots[0]).children[0].children[0].relation == "contribute-to"


def test_several_parents_counts_belong_to_only():
    h = build_hierarchy([
        e("A", "P1"), e("A", "P2"), e("B", "P1"), e("B", "Class", "INSTANCE_OF"),
        e("C", "P1"), e("C", "W1", "CONTRIBUTE_TO"), e("C", "W2", "CONTRIBUTE_TO"),
    ])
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
