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


# --- Blocks: sections in chunking.split_by_block ----------------------------

BLOCKS = frozenset({("Literature", "Content")})
LIT = "Literature/Phép lạ của sự tỉnh thức.md"


@pytest.fixture
def lit(settings):
    def _parse(body: str, path: str = LIT):
        return parse_note(path, "---\ntags: [literature/book]\n---\n" + body, settings.parser, settings.relations)
    return _parse


def blocks_of(note, max_tokens: int = MAX):
    return chunker.chunk(note, word_count, max_tokens, BLOCKS)


def test_each_top_level_bullet_and_paragraph_is_its_own_block(lit):
    cs = blocks_of(lit(
        "# Summary\nA summary.\n"
        "# Content\nOpening paragraph\nstill the same paragraph.\n\n"
        "- [[Quán niệm]] first idea\n\t- nested detail\n\t\t- deeper\n"
        "- second idea\n\nClosing paragraph.\n"
        "## Practice\n- third idea\n"
    ))
    assert [(c.section, c.block) for c in cs] == [
        ("Summary", None), ("Content", 0), ("Content", 1), ("Content", 2), ("Content", 3), ("Content", 4),
    ]
    assert [c.text for c in cs[1:]] == [
        "Opening paragraph\nstill the same paragraph.",
        "- [[Quán niệm]] first idea\n\t- nested detail\n\t\t- deeper",
        "- second idea",
        "Closing paragraph.",
        "- third idea",
    ]
    assert cs[5].heading_path == "Content > Practice"
    assert cs[5].embed_text == "Phép lạ của sự tỉnh thức > Content > Practice\n\n- third idea"
    assert [c.order for c in cs] == list(range(6))
    assert cs[0].text_tokens is None and cs[0].link_keys == []
    assert [c.text_tokens for c in cs[1:]] == [word_count(c.text) for c in cs[1:]]


def test_a_blank_line_inside_a_bullet_keeps_its_indented_lines(lit):
    cs = blocks_of(lit("# Content\n- idea\n\n\t- detail after a blank line\n\nNot indented: a paragraph.\n"))
    assert [c.text for c in cs] == ["- idea\n\n\t- detail after a blank line", "Not indented: a paragraph."]


def test_fenced_code_with_blank_lines_stays_in_one_block(lit):
    cs = blocks_of(lit("# Content\n```\nline one\n\nline two\n```\n"))
    assert len(cs) == 1


def test_other_entities_and_sections_chunk_as_before(lit, parse):
    evergreen = parse("# Notes\n- one\n- two\n")
    assert [c.block for c in blocks_of(evergreen)] == [None]
    summary = lit("# Summary\n- one\n- two\n")
    assert [c.text for c in blocks_of(summary)] == ["- one\n- two"]


def test_a_long_block_splits_and_its_parts_share_the_block(lit):
    nested = "\n".join(f"\t- detail {i} " + " ".join(["w"] * 8) for i in range(6))
    cs = blocks_of(lit(f"# Content\n- [[Big idea]] root\n{nested}\n- next\n"), max_tokens=30)
    big = [c for c in cs if c.block == 0]
    assert len(big) > 1
    assert all(word_count(c.text) <= 30 for c in big)
    assert all(c.link_keys == ["big idea"] for c in big)
    assert [c.block for c in cs if c not in big] == [1]
    assert lines("\n".join(c.text for c in big)) == lines(f"- [[Big idea]] root\n{nested}")
    # Lines are packed together, not one chunk per line.
    assert len(big) < 7


def test_link_keys_on_a_bullet_include_its_nested_lines():
    block = (
        "- [[Tham ái - Tanha|Tham ái]] and ![[Kinh Pháp Cú - Dhamapada#^334]]\n"
        "\t- [[Dục ái - Kamatanha]]\n\t\t- [[Tôn giả Ananda]] and [[Tham ái - Tanha]] again"
    )
    assert chunker.link_keys(block) == [
        "tham ái - tanha", "kinh pháp cú - dhamapada", "dục ái - kamatanha", "tôn giả ananda",
    ]


def test_link_keys_in_a_paragraph_come_from_every_line():
    block = "See [[Evergreen/Quán niệm.md#Định nghĩa|quán]],\nthen [[Chân tâm]] and [[Quán niệm]] again; [[#^local]]."
    assert chunker.link_keys(block) == ["quán niệm", "chân tâm"]


def test_link_keys_skip_inline_code_and_normalize_nfd():
    nfd = unicodedata.normalize("NFD", "- [[Tham ái]] `[[Not a link]]`")
    assert chunker.link_keys(nfd) == [unicodedata.normalize("NFC", "tham ái")]


def test_every_word_of_a_block_section_is_in_some_block(records):
    for note in records.values():
        cs = chunker.chunk(note, word_count, 15, frozenset({(note.node.label, s.section) for s in note.sections}))
        assert all(word_count(c.text) <= 15 for c in cs), note.path
        got = [w for c in cs for w in c.text.split()]
        want = [w for s in note.sections for w in s.text.split()]
        assert sorted(got) == sorted(want), note.path


def test_stamp_changes_with_the_rules_and_the_settings_that_move_boundaries(settings, monkeypatch):
    cfg = settings.chunking
    base = chunker.stamp(cfg)
    assert chunker.stamp(cfg.model_copy()) == base
    assert chunker.stamp(cfg.model_copy(update={"max_chunk_tokens": 500})) != base
    assert chunker.stamp(cfg.model_copy(update={"split_by_block": []})) != base
    assert chunker.stamp(cfg.model_copy(update={"split_by_block": ["Literature.Content", "Artifact.Learnings"]})) != base
    monkeypatch.setattr(chunker, "CHUNKING_VERSION", chunker.CHUNKING_VERSION + 1)
    assert chunker.stamp(cfg) != base


@pytest.mark.parametrize("bad", ["Content", "Literature.", "Book.Content"])
def test_split_by_block_entries_are_entity_dot_section(bad):
    from pydantic import ValidationError

    from vaultgraph.config import ChunkingConfig

    with pytest.raises(ValidationError):
        ChunkingConfig(split_by_block=[bad])


@pytest.mark.parametrize("field", ["from", "to"])
def test_blocks_entities_must_be_note_entities(field):
    from pydantic import ValidationError

    from vaultgraph.config import BlocksConfig

    with pytest.raises(ValidationError):
        BlocksConfig.model_validate({field: ["Book"]})
    assert BlocksConfig.model_validate({field: ["Reference"]})
