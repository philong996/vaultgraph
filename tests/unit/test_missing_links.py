"""Missing link suggestions: the pure steps, without Neo4j."""

from __future__ import annotations

from vaultgraph.api.deps import AppState
from vaultgraph.suggestions.missing_links import (
    Pair,
    excerpt,
    merge_directions,
    neighbours,
    paste_line,
    rank_of,
    rank_pairs,
    recall_at,
    relation_name,
)


def row(a, b, score, linked=False):
    return {"a": a, "b": b, "score": score, "a_chunk": f"{a}#c", "b_chunk": f"{b}#c", "linked": linked}


def pair(a, b, score, linked=False):
    return Pair(a, b, score, f"{a}#c", f"{b}#c", linked)


# --- merge_directions -----------------------------------------------------------------


def test_both_directions_become_one_pair_with_the_higher_score_and_its_chunks():
    merged = merge_directions([
        {"a": "B.md", "b": "A.md", "score": 0.9, "a_chunk": "B#2", "b_chunk": "A#1", "linked": False},
        {"a": "A.md", "b": "B.md", "score": 0.8, "a_chunk": "A#3", "b_chunk": "B#4", "linked": False},
    ])
    assert list(merged) == [("A.md", "B.md")]
    p = merged[("A.md", "B.md")]
    # B asked the index, so its chunk is B's side once the pair is put in path order.
    assert (p.a, p.b, p.score, p.a_chunk, p.b_chunk) == ("A.md", "B.md", 0.9, "A#1", "B#2")


def test_one_direction_is_enough():
    assert merge_directions([row("Z.md", "A.md", 0.7)])[("A.md", "Z.md")].score == 0.7


# --- rank_pairs -----------------------------------------------------------------------


def test_rank_pairs_drops_linked_and_low_pairs_and_sorts_best_first():
    pairs = [pair("A.md", "B.md", 0.81), pair("A.md", "C.md", 0.95, linked=True), pair("B.md", "C.md", 0.79),
             pair("C.md", "D.md", 0.90), pair("A.md", "D.md", 0.80)]
    assert [(p.a, p.b) for p in rank_pairs(pairs, 0.80)] == [("C.md", "D.md"), ("A.md", "B.md"), ("A.md", "D.md")]


def test_equal_scores_keep_a_stable_order():
    pairs = [pair("B.md", "C.md", 0.9), pair("A.md", "C.md", 0.9)]
    assert [p.a for p in rank_pairs(pairs, 0.0)] == ["A.md", "B.md"]


# --- rank_of and recall ---------------------------------------------------------------


def test_held_out_target_is_ranked_among_unlinked_neighbours_only():
    near = neighbours([
        pair("A.md", "L.md", 0.99, linked=True),  # another linked note: left out
        pair("A.md", "X.md", 0.95),
        pair("A.md", "T.md", 0.90, linked=True),  # the held-out relation: ranked as unlinked
        pair("A.md", "Y.md", 0.85),
    ])
    assert rank_of(near["A.md"], "T.md") == 2
    assert rank_of(near["A.md"], "Y.md") == 2  # when Y is held out, T is just another linked note


def test_a_target_the_index_did_not_return_is_a_miss():
    assert rank_of(neighbours([pair("A.md", "X.md", 0.9)])["A.md"], "T.md") is None
    assert rank_of([], "T.md") is None


def test_neighbours_go_both_ways():
    near = neighbours([pair("A.md", "B.md", 0.9)])
    assert near["B.md"] == [("A.md", 0.9, False)]


def test_recall_at_k():
    got = recall_at([1, 3, 7, None], [1, 5, 10])
    assert [(r.k, r.found, r.recall) for r in got] == [(1, 1, 0.25), (5, 2, 0.5), (10, 3, 0.75)]
    assert recall_at([], [5])[0].recall == 0.0


# --- Presentation -----------------------------------------------------------------------


def test_paste_line_uses_the_title_including_vietnamese():
    assert paste_line("Evergreen/Cà phê phin - Phin coffee.md") == "[[Cà phê phin - Phin coffee]]"
    assert paste_line("Literature/Deep Work.md") == "[[Deep Work]]"


def test_excerpt_is_one_line_and_cut():
    assert excerpt("a\n  b\tc") == "a b c"
    assert excerpt("x" * 300, 10) == "x" * 9 + "…"
    assert excerpt(None) == ""


def test_relation_name():
    assert relation_name("CONTRIBUTE_TO") == "contribute-to"


# --- The cache --------------------------------------------------------------------------


def test_cache_recomputes_only_when_the_stamp_changes(settings):
    st = AppState(settings=settings, client=None)  # type: ignore[arg-type]
    calls = []

    def compute():
        calls.append(1)
        return len(calls)

    assert st.cached("x", "s1", compute) == 1
    assert st.cached("x", "s1", compute) == 1
    assert st.cached("x", "s2", compute) == 2


def test_a_cached_value_can_read_another_cached_value(settings):
    st = AppState(settings=settings, client=None)  # type: ignore[arg-type]
    assert st.cached("outer", "s", lambda: st.cached("inner", "s", lambda: 1) + 1) == 2
