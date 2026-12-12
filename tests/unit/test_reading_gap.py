"""Blocks from rows: merging split blocks, the states, and the evaluation (no Neo4j)."""

from __future__ import annotations

import pytest

from vaultgraph.config import BlocksConfig
from vaultgraph.features import reading_gap as bl

CFG = BlocksConfig(min_tokens=15, min_score=0.8, matches=2)


def chunk(block: int, text: str, tokens: int, keys=(), heading="Content"):
    return {"block": block, "heading_path": heading, "text": text, "text_tokens": tokens, "link_keys": list(keys)}


def near(block: int, path: str, score: float, label="Evergreen"):
    return {"block": block, "path": path, "label": label, "score": score, "heading": "Notes", "text": "x", "empty": False}


def linked(block: int, key: str, path: str | None, score: float | None = 0.7, label="Evergreen"):
    return {**near(block, path, score, label), "key": key} if path else {"block": block, "key": key, "path": None}


def test_parts_of_a_split_block_are_joined_and_their_tokens_added():
    merged = bl.merge_chunks([chunk(0, "- part one", 400, ["a"]), chunk(0, "\t- part two", 400, ["a"]), chunk(1, "- next", 3)])
    assert list(merged) == [0, 1]
    assert merged[0].texts == ["- part one", "\t- part two"] and merged[0].tokens == 800
    assert merged[0].keys == {"a": False}


def test_states_in_order_of_precedence():
    m = bl.merge_chunks([
        chunk(0, "linked and short", 3, ["e"]),
        chunk(1, "short", 3),
        chunk(2, "similar", 20),
        chunk(3, "new", 20),
        chunk(4, "new, nothing near", 20),
    ])
    bl.add_nearest(m, [near(1, "E/1.md", 0.99), near(2, "E/2.md", 0.8), near(3, "E/3.md", 0.79)])
    bl.add_linked(m, [linked(0, "e", "E/e.md")], ["Evergreen"])
    assert [bl.to_block(b, CFG).state for b in m.values()] == ["linked", "short", "similar", "new", "new"]


def test_unlinked_notes_under_min_match_score_are_not_listed_but_linked_ones_are():
    cfg = BlocksConfig(min_tokens=15, min_score=0.85, min_match_score=0.80, matches=3)
    m = bl.merge_chunks([chunk(0, "- an idea", 40)])
    bl.add_nearest(m, [near(0, "E/a.md", 0.84), near(0, "E/b.md", 0.80), near(0, "E/c.md", 0.79)])
    bl.add_linked(m, [linked(0, "l", "E/l.md", 0.60)], ["Evergreen"])
    b = bl.to_block(m[0], cfg)
    assert [(x.path, x.linked) for x in b.matches] == [("E/l.md", True), ("E/a.md", False), ("E/b.md", False)]
    m = bl.merge_chunks([chunk(0, "- an idea", 40)])
    bl.add_nearest(m, [near(0, "E/c.md", 0.79)])
    b = bl.to_block(m[0], cfg)
    assert (b.state, b.matches) == ("new", [])


def test_min_match_score_may_not_exceed_min_score():
    with pytest.raises(ValueError):
        BlocksConfig(min_score=0.80, min_match_score=0.85)


def test_matches_put_linked_notes_first_then_the_nearest_others_up_to_the_limit():
    m = bl.merge_chunks([chunk(0, "t", 20, ["e"])])
    bl.add_nearest(m, [near(0, "E/a.md", 0.9), near(0, "E/e.md", 0.95), near(0, "E/b.md", 0.85), near(0, "E/c.md", 0.84)])
    bl.add_linked(m, [linked(0, "e", "E/e.md", 0.95)], ["Evergreen"])
    b = bl.to_block(m[0], CFG)
    assert [(x.path, x.linked) for x in b.matches] == [("E/e.md", True), ("E/a.md", False), ("E/b.md", False)]


def test_the_best_part_of_a_split_block_counts():
    m = bl.merge_chunks([chunk(0, "a", 400), chunk(0, "b", 400)])
    bl.add_nearest(m, [near(0, "E/a.md", 0.7), near(0, "E/a.md", 0.85)])
    assert bl.to_block(m[0], CFG).matches[0].score == 0.85


def test_unresolved_keys_and_links_outside_to():
    m = bl.merge_chunks([chunk(0, "t", 20, ["gone", "ada"])])
    bl.add_linked(m, [linked(0, "gone", None), linked(0, "ada", "R/ada.md", label="Reference")], ["Evergreen"])
    b = bl.to_block(m[0], CFG)
    assert b.unresolved == ["gone"] and b.state == "new"


def test_counts_have_every_state():
    assert bl.count_states([]) == {"linked": 0, "short": 0, "similar": 0, "new": 0}


def test_evaluation_ranks_the_one_linked_note_among_the_nearest():
    m = bl.merge_chunks([
        chunk(0, "first", 20, ["e"]),     # linked note ranked 1st
        chunk(1, "second", 20, ["f"]),    # ranked 2nd
        chunk(2, "short", 3, ["g"]),      # short, evaluated apart
        chunk(3, "unlinked", 20),         # best 0.9: similar
        chunk(4, "unlinked short", 3),
    ])
    bl.add_nearest(m, [
        near(0, "E/e.md", 0.9), near(0, "E/x.md", 0.8),
        near(1, "E/x.md", 0.95), near(1, "E/f.md", 0.9),
        near(2, "E/g.md", 0.9),
        near(3, "E/x.md", 0.9),
    ])
    bl.add_linked(m, [linked(0, "e", "E/e.md", 0.9), linked(1, "f", "E/f.md", 0.9), linked(2, "g", "E/g.md", 0.9)],
                  ["Evergreen"])
    ev = bl.evaluate(list(m.values()), CFG)
    assert ev.evaluated == 2
    assert [(r.k, r.found) for r in ev.recall] == [(1, 1), (3, 2)]
    assert ev.short_evaluated == 1 and ev.short_recall[0].found == 1
    assert (ev.short, ev.unlinked, ev.unlinked_similar) == (1, 1, 1)
    assert ev.best_other_score.count == 2 and ev.best_other_score.median == 0.875


def test_spread_handles_few_scores():
    assert bl.spread([]).median is None
    assert bl.spread([0.5]).p10 == 0.5
