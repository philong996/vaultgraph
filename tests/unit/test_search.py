"""Full-text query escaping and the best chunk per note."""

from __future__ import annotations

from vaultgraph.features.common import any_kind, kind
from vaultgraph.features.search import best_per_note, lucene_query


def test_lucene_syntax_is_escaped_and_operators_become_words():
    assert lucene_query("C++ (book)") == r"+c\+\+ +\(book\)"
    assert lucene_query('a AND "b" OR c:d*') == r'+a +and +\"b\" +or +c\:d\*'
    assert lucene_query("  ") == ""


def test_every_word_is_required_in_any_order():
    assert lucene_query("phê  Cà") == "+phe +ca"  # the index holds text without accents


def test_lucene_query_is_nfc():
    decomposed = "Cà phê"  # "Cà phê" in NFD, as macOS may store it
    assert lucene_query(decomposed) == "+ca +phe"


def test_best_per_note_keeps_the_best_chunk_of_each_note():
    rows = [
        {"path": "a.md", "uid": "a:0", "heading_path": "Notes", "text": "x", "score": 0.5},
        {"path": "b.md", "uid": "b:0", "heading_path": "Notes", "text": "y", "score": 0.9},
        {"path": "a.md", "uid": "a:1", "heading_path": "Notes", "text": "z", "score": 0.7},
    ]
    hits = best_per_note(rows, 10)
    assert [(h.path, h.uid) for h in hits] == [("b.md", "b:0"), ("a.md", "a:1")]
    assert len(best_per_note(rows, 1)) == 1


def test_a_kind_is_one_type_and_a_subtype_in_any_case():
    assert kind() == {"type": None, "subtype": None} and any_kind(kind())
    assert kind("Evergreen", " Concept ") == {"type": "Evergreen", "subtype": "concept"}
    assert kind(subtype="  ") == {"type": None, "subtype": None}  # a blank subtype is no filter
    assert not any_kind(kind(subtype="book"))
