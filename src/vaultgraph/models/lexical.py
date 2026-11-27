"""Lexical graph records: the text of a note (see 02-graph-design.md, Lexical graph).

`Section` comes from the parser; `Chunk` is what `embed.chunker` builds from
the sections and what becomes a `:Chunk` node (specs/03-embedding-chunks/spec.md).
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


class ChunkHit(BaseModel):
    """One `search` result: the best-scoring chunk of a note."""

    path: str
    uid: str
    heading_path: str
    text: str
    score: float
