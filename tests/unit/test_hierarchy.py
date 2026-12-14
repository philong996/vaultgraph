"""Hierarchy, without Neo4j."""

from datetime import datetime, timezone

import pytest

from vaultgraph.config import RelationsConfig
from vaultgraph.features import hierarchy
from vaultgraph.features.hierarchy import build_forest, focus, index_of, rank_hits

RELATIONS = ["belong-to", "instance-of", "contribute-to"]


def p(name):
    return f"Evergreen/{name}.md"


def e(child, parent, relation="BELONG_TO", child_mtime=None, parent_mtime=None):
    return {"child": p(child), "relation": relation, "parent": p(parent), "child_mtime": child_mtime, "parent_mtime": parent_mtime}


def forest(*edges):
    return build_forest(list(edges), RELATIONS)


def names(paths):
    return [x.rsplit("/", 1)[-1][:-3] for x in paths]


# --- Index -----------------------------------------------------------------------


def test_index_rows_sizes_depths_and_relations():
    f = forest(e("Mid", "Root"), e("Leaf", "Mid"), e("Inst", "Mid", "INSTANCE_OF"), e("X", "Other", "CONTRIBUTE_TO"))
    idx = index_of(f)
    assert idx.relations == RELATIONS and idx.cycles == []
    assert [(names([t.root])[0], t.size, t.depth, t.relations) for t in idx.trees] == [
        ("Root", 3, 2, ["belong-to", "instance-of"]),
        ("Other", 1, 1, ["contribute-to"]),
    ]


def test_a_note_under_two_parents_counts_once():
    f = forest(e("A", "Root"), e("B", "Root"), e("C", "A"), e("C", "B"))
    (tree,) = index_of(f).trees
    assert tree.size == 3 and tree.depth == 2


def test_changed_is_the_newest_mtime_in_the_tree():
    old, new = datetime(2026, 1, 1, tzinfo=timezone.utc), datetime(2026, 6, 1, tzinfo=timezone.utc)
    f = forest(e("A", "Root", child_mtime=old, parent_mtime=old), e("B", "A", child_mtime=new, parent_mtime=old))
    assert index_of(f).trees[0].changed == new


def test_ties_sort_by_title_with_accents_folded():
    f = forest(e("x", "Đạo"), e("y", "Dao b"), e("z", "Cà"))
    assert names(t.root for t in index_of(f).trees) == ["Cà", "Đạo", "Dao b"]


def test_cycles_are_found_once_and_never_loop():
    f = forest(e("A", "B"), e("B", "C"), e("C", "A"), e("D", "D"), e("A", "Root"))
    assert [names(c) for c in f.cycles] == [["A", "B", "C"], ["D"]]
    (tree,) = index_of(f).trees
    assert names([tree.root]) == ["Root"] and tree.size == 3


def test_two_relations_between_two_notes_keep_one_edge_in_config_order():
    f = forest(e("A", "Root", "CONTRIBUTE_TO"), e("A", "Root", "BELONG_TO"))
    assert f.edges == [(p("A"), "belong-to", p("Root"))]


# --- Focus -----------------------------------------------------------------------


def test_one_tree_ancestors_and_siblings():
    f = forest(e("Mid", "Root"), e("Leaf", "Mid"), e("Inst", "Mid", "INSTANCE_OF"), e("Other mid", "Root"))
    h = focus(f, p("Leaf"))
    (path,) = h.paths
    assert h.selected == 0
    assert (names([path.root]), path.level, path.tree_size, path.tree_depth) == (["Root"], 2, 4, 2)
    assert [(names([a.path])[0], a.level, a.relation) for a in path.ancestors] == [("Root", 0, None), ("Mid", 1, "belong-to")]
    assert path.ancestors[0].siblings == []
    assert [(names([s.path])[0], s.relation) for s in path.ancestors[1].siblings] == [("Other mid", "belong-to")]
    assert path.note_relation == "belong-to"
    assert [(names([s.path])[0], s.relation) for s in path.siblings] == [("Inst", "instance-of")]


def test_a_root_has_one_path_with_no_ancestors():
    h = focus(forest(e("A", "Root")), p("Root"))
    (path,) = h.paths
    assert path.ancestors == [] and path.level == 0 and path.note_relation is None and h.size == 1


def test_two_trees_the_largest_first_and_root_selects():
    f = forest(e("N", "Small"), e("N", "Big"), e("Other", "Big"))
    h = focus(f, p("N"))
    assert [names([x.root])[0] for x in h.paths] == ["Big", "Small"] and h.selected == 0
    assert focus(f, p("N"), root=p("Small")).selected == 1
    assert focus(f, p("N"), root=p("Nowhere")).selected == 0  # a stale root falls back


def test_a_note_in_no_tree():
    h = focus(forest(e("A", "Root")), p("Alone"))
    assert h.paths == [] and h.selected is None and h.below == [] and h.size == 0


def test_two_paths_to_one_root_each_keep_their_ancestors():
    f = forest(e("B", "A"), e("C", "A"), e("B2", "B"), e("C2", "C"), e("D", "B2"), e("D", "C2"), e("X", "D"))
    h = focus(f, p("X"))
    assert [names(a.path for a in x.ancestors) for x in h.paths] == [["A", "B", "B2", "D"], ["A", "C", "C2", "D"]]
    assert focus(f, p("X"), root=p("A")).selected == 0


def test_paths_never_loop_through_a_cycle():
    f = forest(e("A", "B"), e("B", "A"), e("A", "Root"))
    h = focus(f, p("B"))
    assert [names([a.path for a in x.ancestors]) for x in h.paths] == [["Root", "A"]]
    assert [names(c) for c in h.cycles] == [["A", "B"]]


def test_paths_are_capped():
    edges = [e("X", f"P{i}") for i in range(hierarchy.MAX_PATHS + 5)]
    assert len(focus(forest(*edges), p("X")).paths) == hierarchy.MAX_PATHS


def test_below_depth_truncated_and_size():
    f = forest(e("A", "N"), e("B", "A"), e("C", "B"), e("D", "N", "INSTANCE_OF"))

    def shape(nodes):
        return [(names([b.path])[0], b.level, b.size, b.truncated, shape(b.children)) for b in nodes]

    assert shape(focus(f, p("N"), down=1).below) == [("A", 1, 2, True, []), ("D", 1, 0, False, [])]
    assert shape(focus(f, p("N"), down=2).below) == [("A", 1, 2, False, [("B", 2, 1, True, [])]), ("D", 1, 0, False, [])]
    assert shape(focus(f, p("N"), down=None).below)[0] == ("A", 1, 2, False, [("B", 2, 1, False, [("C", 3, 0, False, [])])])


def test_a_note_reached_twice_below_shows_under_each_parent():
    f = forest(e("A", "N"), e("B", "N"), e("X", "A"), e("X", "B"))
    h = focus(f, p("N"), down=None)
    assert [[names([c.path])[0] for c in b.children] for b in h.below] == [["X"], ["X"]]
    assert h.size == 3


def test_relations_below_count_every_edge_below():
    f = forest(e("A", "N"), e("B", "A", "INSTANCE_OF"), e("C", "B", "INSTANCE_OF"), e("D", "N", "CONTRIBUTE_TO"), e("N", "Top"))
    h = focus(f, p("N"), down=1)
    assert h.relations_below == {"belong-to": 1, "instance-of": 2, "contribute-to": 1}
    assert sum(h.relations_below.values()) == len(f.edges_below(p("N")))


def test_sizes_agree_between_index_focus_and_paths():
    f = forest(e("A", "Root"), e("B", "A"), e("C", "Root", "INSTANCE_OF"), e("B", "C"))
    (tree,) = index_of(f).trees
    assert focus(f, p("Root")).size == tree.size == focus(f, p("B")).paths[0].tree_size


# --- Search ----------------------------------------------------------------------


def row(name, in_links=0, aliases=()):
    return {"path": p(name), "title": name, "label": "Evergreen", "subtype": None, "aliases": list(aliases), "in_links": in_links}


def test_search_order_exact_then_in_a_tree_then_the_rest():
    f = forest(e("Data Ingestion", "Data Engineering"), e("Data Engineering", "Data Platform"))
    rows = [row("Data"), row("Data Ingestion"), row("Database", in_links=50), row("Data Platform")]
    hits = rank_hits(f, rows, "data", 8)
    assert [h.title for h in hits] == ["Data", "Data Ingestion", "Data Platform", "Database"]
    by = {h.title: h for h in hits}
    assert (by["Data Platform"].is_root, by["Data Platform"].size, by["Data Platform"].trees) == (True, 2, 1)
    assert (names([by["Data Ingestion"].root]), by["Data Ingestion"].level, by["Data Ingestion"].trees) == (["Data Platform"], 2, 1)
    assert (by["Database"].trees, by["Database"].root, by["Database"].level) == (0, None, None)


def test_search_folds_accents_and_limits():
    f = forest(e("Chánh Kiến", "Bát Chánh Đạo"))
    hits = rank_hits(f, [row("Bát Chánh Đạo"), row("Chánh Kiến")], "bat chanh dao", 8)
    assert [h.title for h in hits] == ["Bát Chánh Đạo"]
    assert len(rank_hits(f, [row("Bát Chánh Đạo"), row("Chánh Kiến")], "chanh", 1)) == 1
    assert rank_hits(f, [row("A")], "  ", 8) == []


# --- Config ----------------------------------------------------------------------


def test_hierarchy_relations_must_be_in_the_vocabulary():
    with pytest.raises(ValueError, match="relations.hierarchy lists come-from"):
        RelationsConfig(vocabulary=["belong-to"], hierarchy=["belong-to", "come-from"])
    assert RelationsConfig(vocabulary=["belong-to"], hierarchy=["belong-to"]).hierarchy == ["belong-to"]
