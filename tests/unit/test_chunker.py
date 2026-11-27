"""Chunking (specs/03-embedding-chunks/spec.md, Chunking). A word counter stands in for the tokenizer."""

from __future__ import annotations

import unicodedata

import pytest

from tests.fakes import word_count
from vaultgraph.embed import chunker
from vaultgraph.vault.parser import parse_note

MAX = 800


@pytest.fixture
def parse(settings):
    def _parse(body: str, path: str = "Evergreen/Tham ái - Tanha.md"):
        return parse_note(path, "---\ntags: [evergreen/concept]\n---\n" + body, settings.parser, settings.relations)
    return _parse


def chunks_of(note, max_tokens: int = MAX):
    return chunker.chunk(note, word_count, max_tokens)


def test_one_chunk_per_top_level_section_with_subheadings_inside(parse):
    note = parse(
        "# Notes\nIntro line.\n## Definition\nTanha is craving.\n## Examples\n- sense pleasure\n"
        "### Subtle forms\n- becoming\n# Summary\nShort summary.\n# Activities\n- dropped\n"
    )
    cs = chunks_of(note)
    assert [c.section for c in cs] == ["Notes", "Summary"]
    notes = cs[0]
    assert notes.heading_path == "Notes"
    assert notes.text == (
        "Intro line.\n\n## Definition\nTanha is craving.\n\n## Examples\n- sense pleasure\n\n"
        "### Subtle forms\n- becoming"
    )
    assert notes.embed_text == "Tham ái - Tanha > Notes\n\n" + notes.text
    assert [c.order for c in cs] == [0, 1]
    assert [c.uid for c in cs] == ["Evergreen/Tham ái - Tanha.md:0", "Evergreen/Tham ái - Tanha.md:1"]
    assert notes.tokens == word_count(notes.embed_text)
    assert "dropped" not in "".join(c.text for c in cs)


def test_preamble_is_its_own_chunk_with_the_title_alone(parse):
    cs = chunks_of(parse("Text before any heading.\n# Notes\n- a note\n"))
    assert [(c.section, c.heading_path) for c in cs] == [("", ""), ("Notes", "Notes")]
    assert cs[0].embed_text == "Tham ái - Tanha\n\nText before any heading."


def test_empty_note_gets_no_chunks(parse):
    assert chunks_of(parse("# Notes\n\n# Activities\n- [ ] task\n")) == []


def test_first_block_without_its_own_text_puts_the_subheading_in_the_prefix(parse):
    cs = chunks_of(parse("# Notes\n## Definition\nOnly here.\n"))
    assert [(c.heading_path, c.text) for c in cs] == [("Notes > Definition", "Only here.")]
    assert cs[0].embed_text.startswith("Tham ái - Tanha > Notes > Definition\n\n")


def lines(text: str) -> list[str]:
    return [ln for ln in text.split("\n") if ln.strip() and not ln.startswith("#")]


def test_long_section_splits_between_heading_blocks_first(parse):
    a = " ".join(["alpha"] * 40)
    b = " ".join(["beta"] * 40)
    c = " ".join(["gamma"] * 40)
    cs = chunks_of(parse(f"# Notes\n{a}\n## B\n{b}\n## C\n{c}\n"), max_tokens=70)
    assert [ch.heading_path for ch in cs] == ["Notes", "Notes > B", "Notes > C"]
    assert [ch.text for ch in cs] == [a, b, c]  # the heading of each chunk's first block is in the prefix


def test_blocks_that_fit_are_packed_together(parse):
    cs = chunks_of(parse("# Notes\none two\n## B\nthree four\n## C\n" + " ".join(["x"] * 8) + "\n"), max_tokens=12)
    assert [ch.heading_path for ch in cs] == ["Notes", "Notes > C"]
    assert cs[0].text == "one two\n\n## B\nthree four"


def test_long_block_splits_at_top_level_bullets_keeping_nested_ones(parse):
    items = "\n".join(f"- item {i} " + " ".join(["w"] * 8) + f"\n\t- child of {i}" for i in range(6))
    cs = chunks_of(parse(f"# Notes\n{items}\n"), max_tokens=30)
    assert len(cs) > 1
    for ch in cs:
        assert word_count(ch.text) <= 30
        for ln in ch.text.split("\n"):
            if ln.startswith("\t- child of"):
                i = ln.rsplit(" ", 1)[-1]
                assert f"- item {i} " in ch.text  # nested bullet stays with its parent
    assert sum((lines(ch.text) for ch in cs), []) == lines(items)


def test_long_paragraph_splits_at_words_as_last_resort(parse):
    para = " ".join(f"w{i}" for i in range(100))
    cs = chunks_of(parse(f"# Notes\n{para}\n"), max_tokens=30)
    assert all(word_count(ch.text) <= 30 for ch in cs)
    assert " ".join(ch.text for ch in cs) == para
    assert all(ch.heading_path == "Notes" for ch in cs)


def test_a_single_huge_word_is_cut_by_characters(parse):
    word = "x" * 50
    cs = chunker.chunk(parse(f"# Notes\n{word}\n"), len, 20)
    assert [len(c.text) for c in cs] == [20, 20, 10]


def test_no_chunk_over_the_limit_and_no_word_lost(records):
    for note in records.values():
        cs = chunks_of(note, max_tokens=15)
        assert all(word_count(c.text) <= 15 for c in cs), note.path
        assert [c.order for c in cs] == list(range(len(cs)))
        if note.node.is_empty:
            assert cs == []
            continue
        # Every word of the kept sections is in some chunk, and nothing else is,
        # apart from the heading lines added for subheadings.
        headings = {chunker._heading_line(s) for s in note.sections}
        got = [w for c in cs for ln in c.text.split("\n") if ln not in headings for w in ln.split()]
        want = [w for s in note.sections for w in s.text.split()]
        assert sorted(got) == sorted(want), note.path


def test_text_hash_changes_with_title_heading_or_text_only(parse):
    base = chunks_of(parse("# Notes\n## Part\nsame text\n"))[0]
    again = chunks_of(parse("# Notes\n## Part\nsame text\n"))[0]
    retitled = chunks_of(parse("# Notes\n## Part\nsame text\n", path="Evergreen/Other.md"))[0]
    reheaded = chunks_of(parse("# Notes\n## Other part\nsame text\n"))[0]
    edited = chunks_of(parse("# Notes\n## Part\nnew text\n"))[0]
    assert base.text_hash == again.text_hash
    assert len({base.text_hash, retitled.text_hash, reheaded.text_hash, edited.text_hash}) == 4


def test_nfc_and_nfd_text_chunk_the_same(parse):
    body = "# Notes\n- Tham ái là sự khao khát\n"
    path = "Evergreen/Tham ái - Tanha.md"
    nfc_chunks = chunks_of(parse(unicodedata.normalize("NFC", body), unicodedata.normalize("NFC", path)))
    nfd_chunks = chunks_of(parse(unicodedata.normalize("NFD", body), unicodedata.normalize("NFD", path)))
    assert [c.text_hash for c in nfc_chunks] == [c.text_hash for c in nfd_chunks]
    assert nfc_chunks[0].uid == nfd_chunks[0].uid


def test_reuse_keeps_vectors_of_unchanged_text_after_an_insert(parse):
    from vaultgraph.embed import store

    before = chunks_of(parse("# Notes\nfirst\n# Summary\nsecond\n"))
    stored = {c.text_hash: [float(i)] for i, c in enumerate(before)}
    after = chunks_of(parse("Inserted preamble.\n# Notes\nfirst\n# Summary\nsecond changed\n"))
    assert [c.order for c in after] == [0, 1, 2]
    # The preamble is new, Notes moved from order 0 to 1 and keeps its vector, Summary changed.
    assert store.reuse(after, stored) == [None, [0.0], None]
