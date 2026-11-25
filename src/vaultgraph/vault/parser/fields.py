"""Inline Dataview fields whose values are wikilinks.

Forms handled:
- `(belong-to:: [[X]])` and `(belong-to::[[X]])`, several per line
- `(supports:: [[A]], [[B]])`, several links in one value
- a full-line field `belong-to:: [[X]]`, optionally as a bullet
`[key:: value]` fields are removed by the cleaner before this runs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from vaultgraph.models.domain import Chapter, TypedRelation
from vaultgraph.text import parse_link_inner, relation_type
from vaultgraph.vault.parser.links import LINK_RE

PAREN_FIELD_RE = re.compile(r"\(\s*([\w][\w -]*?)\s*::\s*((?:\[\[[^\]\n]*\]\]|[^()\[\]\n])*)\)")
LINE_FIELD_RE = re.compile(r"^\s*(?:[-*+]\s+)?([\w][\w-]*)\s*::\s*(.*\[\[.*)$")
_LIST_MARKER_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def norm_key(k: str) -> str:
    """Dataview treats `has_chapter`, `has-chapter` and `Has Chapter` alike."""
    return re.sub(r"[\s_]+", "-", k.strip().lower())


@dataclass
class FieldResult:
    relations: list[TypedRelation] = field(default_factory=list)
    chapters: list[Chapter] = field(default_factory=list)
    unknown_keys: list[str] = field(default_factory=list)


def extract(
    blocks: list[tuple[str, list[str], list[str]]],
    vocabulary: list[str],
    chapter_key: str,
) -> FieldResult:
    """`blocks` is a list of (heading_path, display_lines, scan_lines)."""
    vocab = {norm_key(v): v for v in vocabulary}
    chapter = norm_key(chapter_key)
    res = FieldResult()

    for section, lines, scan_lines in blocks:
        for display, scan in zip(lines, scan_lines):
            matches = [(m.group(1), m.group(2)) for m in PAREN_FIELD_RE.finditer(scan)]
            if not matches:
                m = LINE_FIELD_RE.match(scan)
                if m:
                    matches = [(m.group(1), m.group(2))]
            evidence = _LIST_MARKER_RE.sub("", display).strip()
            for raw_key, value in matches:
                k = norm_key(raw_key)
                targets = [parse_link_inner(lm.group(2)) for lm in LINK_RE.finditer(value)]
                targets = [t for t in targets if t.target]
                if not targets:
                    continue
                if k == chapter:
                    for t in targets:
                        res.chapters.append(Chapter(target=t.target, order=len(res.chapters) + 1))
                elif k in vocab:
                    for t in targets:
                        res.relations.append(
                            TypedRelation(
                                key=vocab[k],
                                type=relation_type(vocab[k]),
                                target=t.target,
                                display=t.display,
                                evidence=evidence,
                                section=section,
                            )
                        )
                elif k not in res.unknown_keys:
                    res.unknown_keys.append(k)
    return res
