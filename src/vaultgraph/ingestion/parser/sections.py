"""Split the body into heading blocks and keep only the configured sections.

markdown-it gives the heading and code-fence structure with line maps, so a
`# heading` inside a code block is not mistaken for a section.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from markdown_it import MarkdownIt

from vaultgraph.text import key, nfc
from vaultgraph.ingestion.parser import cleaner

_MD = MarkdownIt("commonmark")


@dataclass
class Block:
    section: str  # top-level heading name; "" for the preamble
    heading_path: str
    level: int
    lines: list[str] = field(default_factory=list)  # cleaned, code kept
    scan_lines: list[str] = field(default_factory=list)  # cleaned, code blanked

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def _heading_text(raw: str) -> str:
    return nfc(cleaner.BLOCK_ID_RE.sub(r"\1", raw).strip())


def split_blocks(
    body: str,
    keep_sections: list[str],
    keep_preamble: bool,
    strip_fence_languages: list[str],
) -> list[Block]:
    tokens = _MD.parse(body)
    lines = body.split("\n")
    n = len(lines)

    in_code = [False] * n
    removed = [False] * n
    headings: list[tuple[int, int, str]] = []  # (line, level, text)
    strip_langs = {lang.lower() for lang in strip_fence_languages}

    for i, tok in enumerate(tokens):
        # Indented "code blocks" are treated as prose: in this vault they are
        # nearly always tab-indented bullets or continuation lines.
        if tok.type == "fence" and tok.map:
            start, end = tok.map
            lang = tok.info.strip().split(" ", 1)[0].lower()
            for ln in range(start, min(end, n)):
                if lang in strip_langs:
                    removed[ln] = True
                else:
                    in_code[ln] = True
        elif tok.type == "heading_open" and tok.map:
            level = int(tok.tag[1:])
            text = tokens[i + 1].content if i + 1 < len(tokens) else ""
            headings.append((tok.map[0], level, _heading_text(text)))
            # Setext headings span two lines; drop both from block content.
            for ln in range(tok.map[0], min(tok.map[1], n)):
                removed[ln] = True

    keep = {key(s) for s in keep_sections}
    blocks: list[Block] = []
    bounds = [h[0] for h in headings] + [n]

    if keep_preamble:
        blocks.append(Block(section="", heading_path="", level=0))
        _fill(blocks[-1], lines, range(0, bounds[0]), in_code, removed)

    top = ""
    path: list[tuple[int, str]] = []  # heading stack under the current H1
    for idx, (line, level, text) in enumerate(headings):
        if level == 1:
            top = text
            path = [(1, text)]
        else:
            path = [p for p in path if p[0] < level] + [(level, text)]
        if not top or key(top) not in keep:
            continue
        block = Block(section=top, heading_path=" > ".join(p[1] for p in path), level=level)
        _fill(block, lines, range(line, bounds[idx + 1]), in_code, removed)
        blocks.append(block)

    return [b for b in blocks if b.lines]


def _fill(block: Block, lines: list[str], rng: range, in_code: list[bool], removed: list[bool]) -> None:
    out: list[tuple[str, str]] = []
    for ln in rng:
        if removed[ln]:
            continue
        raw = lines[ln]
        if in_code[ln]:
            out.append((raw.rstrip(), ""))
            continue
        cleaned = cleaner.clean_line(raw)
        if cleaned is None:
            continue
        out.append((cleaned, cleaner.mask_inline_code(cleaned)))

    # Collapse blank runs on the display text while keeping scan lines aligned.
    kept: list[tuple[str, str]] = []
    for text, scan in out:
        if not text.strip() and (not kept or not kept[-1][0].strip()):
            continue
        kept.append((text, scan))
    while kept and not kept[-1][0].strip():
        kept.pop()
    block.lines = [t for t, _ in kept]
    block.scan_lines = [s for _, s in kept]
