"""Lexical graph records: the text of a note (see docs/graph-design.md, Lexical graph).

`Section` comes from the parser; `Chunk` is what `ingestion.chunker` builds from
the sections and what becomes a `:Chunk` node (a `:Chunk:Block` when it has a `block`).
"""

from __future__ import annotations

from pydantic import BaseModel


class Section(BaseModel):
    section: str  # top-level heading, e.g. "Summary"; "" for the preamble
    heading_path: str  # e.g. "Summary > Overview"
    level: int  # heading level of this block (0 for the preamble)
    order: int
    text: str  # cleaned


class Chunk(BaseModel):
    uid: str  # "<path>:<order>"
    path: str  # the note's path
    section: str  # top-level section, "" for the preamble
    heading_path: str  # of the first heading block the chunk starts in
    order: int  # position within the note, 0, 1, 2, ...
    text: str  # chunk text, without the prefix
    embed_text: str  # "<title> > <heading_path>", a blank line, then `text`
    text_hash: str  # SHA-256 of embed_text
    tokens: int  # token count of embed_text
    # Block chunks only (a section in chunking.split_by_block); None/[] on other chunks.
    block: int | None = None  # the block's index in the note; parts of a split block share it
    text_tokens: int | None = None  # token count of `text`, without the prefix
    link_keys: list[str] = []  # title keys of the links anywhere in the block, nested lines included


class ChunkHit(BaseModel):
    """One `search` result: the best-scoring chunk of a note."""

    path: str
    uid: str
    heading_path: str
    text: str
    score: float
