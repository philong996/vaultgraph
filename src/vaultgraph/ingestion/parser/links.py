"""Wikilinks and embeds in kept sections."""

from __future__ import annotations

import re

from vaultgraph.models.domain import Link
from vaultgraph.text import parse_link_inner

LINK_RE = re.compile(r"(!?)\[\[([^\[\]\n]+?)\]\]")


def extract(scan_lines: list[str], section: str) -> list[Link]:
    out: list[Link] = []
    for line in scan_lines:
        for m in LINK_RE.finditer(line):
            t = parse_link_inner(m.group(2))
            out.append(
                Link(
                    target=t.target,
                    subpath=t.subpath,
                    display=t.display,
                    is_embed=m.group(1) == "!",
                    section=section,
                )
            )
    return out
