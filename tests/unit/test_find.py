"""Matching a query to note titles, without Neo4j."""

from __future__ import annotations

from vaultgraph.features.find import find_rank


def test_find_rank_matches_every_word_in_any_order_without_accents():
    assert find_rank("ca phe", "Cà phê phin", []) == 0  # starts with the query
    assert find_rank("phin ca", "Cà phê phin", []) == 1  # each word starts a word
    assert find_rank("he", "Cà phê phin", []) == 2  # inside a word
    assert find_rank("ca tea", "Cà phê phin", []) is None  # every word is needed
    assert find_rank("tanha", "Tham ái", ["Tanha"]) == 0  # an alias counts
    assert find_rank("tham tanha", "Tham ái", ["Tanha"]) is None  # in one name, not across
    assert find_rank("  ", "Cà phê", []) is None
