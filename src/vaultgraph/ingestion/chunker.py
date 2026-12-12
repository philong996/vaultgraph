"""ParsedNote -> chunks. Pure: no Neo4j, no model, only a token-counting function.

The unit is a top-level section (`# Notes` with its subheadings). A section
over `max_tokens` is split, preferring the higher boundaries:

1. between heading blocks, packing whole blocks while they fit;
2. inside a block too long on its own: at blank lines and top-level bullets,
   nested bullets staying with their parent;
3. a paragraph or bullet still too long: at lines, then words, then characters.

`max_tokens` applies to the chunk text. The prefix line is added on top.

A section listed in `split_by_block` (`(entity, section)` pairs, from
`chunking.split_by_block`) is cut differently: one chunk per block, a block
being a top-level bullet with its nested lines or a paragraph outside a bullet.
Block chunks carry `block` (the block's index in the note), `text_tokens` and
`link_keys`; a block over `max_tokens` is split as above, its parts sharing one
`block`.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from vaultgraph.config import ChunkingConfig
from vaultgraph.models.domain import ParsedNote
from vaultgraph.models.lexical import Chunk, Section
from vaultgraph.text import key, parse_link_inner
from vaultgraph.ingestion.parser.cleaner import mask_inline_code
from vaultgraph.ingestion.parser.links import LINK_RE

CountTokens = Callable[[str], int]

# Raise when the chunking rules change: the next `embed` then chunks every note again.
CHUNKING_VERSION = 3

# A top-level list item: no indentation, then a bullet or "1." / "1)".
_TOP_BULLET = re.compile(r"^(?:[-*+]|\d+[.)])\s")
_FENCE = re.compile(r"^\s*(```|~~~)")


@dataclass
class _Part:
    """One piece of a chunk: a whole heading block, or a piece of a split one."""

    heading_block: int  # index of the heading block it comes from
    heading_path: str
    heading_line: str | None  # "## Examples" on a block's first piece; None on continuations
    text: str


SplitByBlock = frozenset[tuple[str, str]]  # (entity, section)


def chunk(
    note: ParsedNote,
    count_tokens: CountTokens,
    max_tokens: int,
    split_by_block: SplitByBlock = frozenset(),
) -> list[Chunk]:
    if note.node.is_empty:
        return []
    title = note.node.title
    out: list[Chunk] = []
    blocks = 0

    def add(section: str, heading_path: str, text: str, **block: object) -> None:
        prefix = f"{title} > {heading_path}" if heading_path else title
        embed_text = f"{prefix}\n\n{text}"
        order = len(out)
        out.append(Chunk(
            uid=f"{note.path}:{order}",
            path=note.path,
            section=section,
            heading_path=heading_path,
            order=order,
            text=text,
            embed_text=embed_text,
            text_hash=text_hash(embed_text),
            tokens=count_tokens(embed_text),
            **block,
        ))

    def fits(text: str) -> bool:
        return count_tokens(text) <= max_tokens

    for group in _groups(note.sections):
        section = group[0].section
        if (note.node.label, section) in split_by_block:
            for s in group:
                for text in _blocks(s.text):
                    links = link_keys(text)
                    for piece in _pack(_split(text, fits), fits):
                        add(section, s.heading_path, piece,
                            block=blocks, text_tokens=count_tokens(piece), link_keys=links)
                    blocks += 1
            continue
        for parts in _pack_group(group, count_tokens, max_tokens):
            text = _render(parts)
            if text.strip():
                add(section, parts[0].heading_path, text)
    return out


def stamp(cfg: ChunkingConfig) -> str:
    """What the chunks were built with: the rules' version and the settings that move
    chunk boundaries. Stored on each note as `chunked_with`; a change re-chunks every note."""
    payload = json.dumps({
        "version": CHUNKING_VERSION,
        "tokenizer": cfg.tokenizer.name,
        "max_chunk_tokens": cfg.max_chunk_tokens,
        "split_by_block": sorted(cfg.split_by_block),
    }, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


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
            out.append("\n" if parts[i - 1].heading_block == p.heading_block else "\n\n")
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


def _blocks(text: str) -> list[str]:
    """A heading block's text cut into blocks: each top-level bullet with its nested
    (indented) lines, and each paragraph outside a bullet. Blank lines end a paragraph;
    inside a bullet they end it only if the next line isn't indented. Fenced code stays whole."""
    out: list[list[str]] = []
    cur: list[str] = []
    in_bullet = blank = in_fence = False

    def close() -> None:
        nonlocal cur
        if cur:
            out.append(cur)
            cur = []

    for line in text.split("\n"):
        if in_fence:
            cur.append(line)
            in_fence = not _FENCE.match(line)
            continue
        if not line.strip():
            blank = True
            if not in_bullet:
                close()
            continue
        indented = line[0] in " \t"
        if _TOP_BULLET.match(line):
            close()
            in_bullet = True
        elif in_bullet and (indented or not blank):
            pass  # nested line, or a lazy continuation of the bullet
        elif blank or in_bullet:
            close()
            in_bullet = False
        if blank and cur:
            cur.append("")
        cur.append(line)
        blank = False
        in_fence = bool(_FENCE.match(line))
    close()
    return ["\n".join(b).strip("\n") for b in out]


def _pack(pieces: list[str], fits: Callable[[str], bool]) -> list[str]:
    """Consecutive pieces of one split block joined by newlines while they fit."""
    out: list[str] = []
    for p in pieces:
        if out and fits(f"{out[-1]}\n{p}"):
            out[-1] = f"{out[-1]}\n{p}"
        else:
            out.append(p)
    return out


def link_keys(block: str) -> list[str]:
    """The link keys of a block, in order, without repeats: the wikilinks and embeds on any of
    its lines, a bullet's nested lines included. A key is the target's file name as
    `title_key` stores it, so `[[folder/Name.md#H|text]]` gives `key("Name")`."""
    keys: list[str] = []
    for line in block.split("\n"):
        for m in LINK_RE.finditer(mask_inline_code(line)):
            target = parse_link_inner(m.group(2)).target
            if not target:
                continue  # a link to a place in this same note
            name = target.rsplit("/", 1)[-1]
            k = key(name[:-3] if name.lower().endswith(".md") else name)
            if k not in keys:
                keys.append(k)
    return keys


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
