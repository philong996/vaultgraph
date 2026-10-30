"""Assemble one note's text into a NoteRecord. Pure: no file system, no Neo4j."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from vaultgraph.config import ParserConfig, RelationsConfig
from vaultgraph.models import NoteRecord, NoteType, Section
from vaultgraph.text import key, nfc, note_title
from vaultgraph.vault.parser import cleaner, fields, frontmatter, links, sections

TYPE_BY_PREFIX: dict[str, NoteType] = {
    "evergreen": "Evergreen",
    "literature": "Literature",
    "reference": "Reference",
    "artifact": "Artifact",
}


def note_type(path: str, tags: list[str]) -> tuple[NoteType | None, str | None, str | None]:
    """(type, subtype, subtype_path). The tag wins; the top folder is the fallback."""
    for tag in tags:
        prefix, _, rest = tag.partition("/")
        t = TYPE_BY_PREFIX.get(prefix.lower())
        if t:
            rest = rest.strip("/").lower() or None
            return t, rest.split("/", 1)[0] if rest else None, rest
    folder = path.split("/", 1)[0].lower() if "/" in path else ""
    return TYPE_BY_PREFIX.get(folder), None, None


def body_hash(tags: list[str], fm: dict, secs: list[Section]) -> str:
    """Hash of the cleaned body, tags and frontmatter; the title is left out.

    Frontmatter is included (beyond the spec's "body and tags") so that an
    edited `author` or `people` field re-triggers its edges.
    """
    payload = json.dumps(
        {
            "tags": sorted(tags),
            "frontmatter": fm,
            "sections": [[s.heading_path, s.text] for s in secs],
        },
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_note(
    path: str,
    text: str,
    parser_cfg: ParserConfig,
    relations_cfg: RelationsConfig,
    mtime: datetime | None = None,
) -> NoteRecord:
    path = nfc(path)
    text = nfc(text).lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    fm, body, errors = frontmatter.split(text)
    body = cleaner.strip_templater(body)

    tag_list = frontmatter.tags(fm)
    ntype, subtype, subtype_path = note_type(path, tag_list)
    if ntype is None:
        errors.append("type: no type tag and not in a typed folder")
        ntype = "Evergreen"

    blocks = sections.split_blocks(
        body,
        keep_sections=parser_cfg.keep_sections,
        keep_preamble=parser_cfg.keep_preamble,
        strip_fence_languages=parser_cfg.strip_fence_languages,
    )
    secs = [
        Section(section=b.section, heading_path=b.heading_path, level=b.level, order=i, text=b.text)
        for i, b in enumerate(blocks)
    ]

    all_links = [lk for b in blocks for lk in links.extract(b.scan_lines, b.heading_path)]
    field_res = fields.extract(
        [(b.heading_path, b.lines, b.scan_lines) for b in blocks],
        vocabulary=relations_cfg.vocabulary,
        chapter_key=relations_cfg.chapter_key,
    )

    role = None
    if field_res.chapters:
        role = "book_parent"
    elif ntype == "Literature" and subtype == "chapter":
        role = "chapter"

    title = note_title(path)
    return NoteRecord(
        path=path,
        title=title,
        title_key=key(title),
        aliases=frontmatter.aliases(fm),
        type=ntype,
        subtype=subtype,
        subtype_path=subtype_path,
        tags=tag_list,
        frontmatter=fm,
        sections=secs,
        links=all_links,
        typed_relations=field_res.relations,
        chapters=field_res.chapters,
        frontmatter_links=frontmatter.links(fm, parser_cfg.frontmatter_link_fields),
        unknown_fields=field_res.unknown_keys,
        role=role,
        is_empty=not secs,
        word_count=sum(len(s.text.split()) for s in secs),
        body_hash=body_hash(tag_list, fm, secs),
        mtime=mtime,
        parse_errors=errors,
    )
