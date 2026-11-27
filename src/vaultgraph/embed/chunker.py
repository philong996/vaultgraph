"""ParsedNote -> chunks. Pure: no Neo4j, no model, only a token-counting function.

The unit is a top-level section (`# Notes` with its subheadings). A section
over `max_tokens` is split, preferring the higher boundaries:

1. between heading blocks, packing whole blocks while they fit;
2. inside a block too long on its own: at blank lines and top-level bullets,
   nested bullets staying with their parent;
3. a paragraph or bullet still too long: at lines, then words, then characters.

`max_tokens` applies to the chunk text. The prefix line is added on top.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass

from vaultgraph.models.domain import ParsedNote
from vaultgraph.models.lexical import Chunk, Section

CountTokens = Callable[[str], int]

# A top-level list item: no indentation, then a bullet or "1." / "1)".
_TOP_BULLET = re.compile(r"^(?:[-*+]|\d+[.)])\s")


@dataclass
class _Part:
    """One piece of a chunk: a whole heading block, or a piece of a split one."""

    block: int  # index of the heading block it comes from
    heading_path: str
    heading_line: str | None  # "## Examples" on a block's first piece; None on continuations
    text: str


def chunk(note: ParsedNote, count_tokens: CountTokens, max_tokens: int) -> list[Chunk]:
    if note.node.is_empty:
        return []
    title = note.node.title
    out: list[Chunk] = []
    for group in _groups(note.sections):
        for parts in _pack_group(group, count_tokens, max_tokens):
            text = _render(parts)
            if not text.strip():
                continue
            heading_path = parts[0].heading_path
            prefix = f"{title} > {heading_path}" if heading_path else title
            embed_text = f"{prefix}\n\n{text}"
            order = len(out)
            out.append(Chunk(
                uid=f"{note.path}:{order}",
                path=note.path,
                section=group[0].section,
                heading_path=heading_path,
                order=order,
                text=text,
                embed_text=embed_text,
                text_hash=text_hash(embed_text),
                tokens=count_tokens(embed_text),
            ))
    return out


def text_hash(embed_text: str) -> str:
    return hashlib.sha256(embed_text.encode("utf-8")).hexdigest()


def _groups(sections: list[Section]) -> list[list[Section]]:
    """Consecutive sections with the same top-level heading. The preamble is its own group."""
    groups: list[list[Section]] = []
    for s in sorted(sections, key=lambda s: s.order):
        if not s.text.strip():
            continue
        if groups and groups[-1][0].section == s.section and s.section != "":
            groups[-1].append(s)
        else:
            groups.append([s])
    return groups


def _heading_line(s: Section) -> str | None:
    if s.level < 1 or not s.heading_path:
        return None
    return "#" * s.level + " " + s.heading_path.rsplit(" > ", 1)[-1]


def _render(parts: list[_Part]) -> str:
    """The chunk text. The first part's heading is in the prefix, so it is left out here.
    Pieces of one block are joined by a newline, different blocks by a blank line."""
    out: list[str] = []
    for i, p in enumerate(parts):
        piece = p.text if i == 0 or p.heading_line is None else f"{p.heading_line}\n{p.text}"
        if i:
            out.append("\n" if parts[i - 1].block == p.block else "\n\n")
        out.append(piece)
    return "".join(out)


def _pack_group(group: list[Section], count_tokens: CountTokens, max_tokens: int) -> list[list[_Part]]:
    def fits(parts: list[_Part]) -> bool:
        return count_tokens(_render(parts)) <= max_tokens

    def fits_text(text: str) -> bool:
        return count_tokens(text) <= max_tokens

    chunks: list[list[_Part]] = []
    cur: list[_Part] = []
    for i, s in enumerate(group):
        text = s.text.strip("\n")
        whole = _Part(i, s.heading_path, _heading_line(s), text)
        if fits(cur + [whole]):
            cur.append(whole)
            continue
        if cur:
            chunks.append(cur)
            cur = []
        if fits([whole]):
            cur = [whole]
            continue
        # Too long on its own: split it, and pack its pieces among themselves only,
        # so a chunk never mixes part of a split block with another block.
        inner: list[_Part] = []
        for j, piece in enumerate(_split(text, fits_text)):
            p = _Part(i, s.heading_path, whole.heading_line if j == 0 else None, piece)
            if inner and not fits(inner + [p]):
                chunks.append(inner)
                inner = []
            inner.append(p)
        if inner:
            chunks.append(inner)
    if cur:
        chunks.append(cur)
    return chunks


def _split(text: str, fits: Callable[[str], bool]) -> list[str]:
    """Pieces of `text` that each fit, cut at the highest boundary that works."""
    if fits(text):
        return [text]
    units = _units(text)
    if len(units) > 1:
        return [p for u in units for p in _split(u, fits)]
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if len(lines) > 1:
        return [p for ln in lines for p in _split(ln, fits)]
    return _split_words(text, fits)


def _units(text: str) -> list[str]:
    """Paragraphs and top-level bullets, each with its nested lines. Blank lines separate."""
    units: list[list[str]] = []
    cur: list[str] = []
    for line in text.split("\n"):
        if not line.strip():
            if cur:
                units.append(cur)
                cur = []
            continue
        if _TOP_BULLET.match(line) and cur:
            units.append(cur)
            cur = []
        cur.append(line)
    if cur:
        units.append(cur)
    return ["\n".join(u) for u in units]


def _split_words(text: str, fits: Callable[[str], bool]) -> list[str]:
    """The last resort: as many words per piece as fit; a word too long alone is cut by characters."""
    pieces: list[str] = []
    cur = ""
    for word in text.split(" "):
        candidate = f"{cur} {word}" if cur else word
        if fits(candidate):
            cur = candidate
            continue
        if cur:
            pieces.append(cur)
            cur = ""
        if fits(word):
            cur = word
        else:
            pieces += _split_chars(word, fits)
    if cur:
        pieces.append(cur)
    return pieces


def _split_chars(text: str, fits: Callable[[str], bool]) -> list[str]:
    pieces: list[str] = []
    while text:
        lo, hi = 1, len(text)  # longest prefix that fits, by binary search
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if fits(text[:mid]):
                lo = mid
            else:
                hi = mid - 1
        pieces.append(text[:lo])
        text = text[lo:]
    return pieces
