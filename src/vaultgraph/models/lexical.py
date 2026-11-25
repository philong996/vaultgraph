"""Lexical graph records: the text of a note (see 02-graph-design.md, Lexical graph).

`:Chunk` nodes are built from these sections in Phase 4.
"""

from __future__ import annotations

from pydantic import BaseModel


class Section(BaseModel):
    section: str  # top-level heading, e.g. "Summary"; "" for the preamble
    heading_path: str  # e.g. "Summary > Overview"
    level: int  # heading level of this block (0 for the preamble)
    order: int
    text: str  # cleaned
