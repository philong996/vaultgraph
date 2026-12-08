"""Text keys and wikilink target parsing.

Every lookup key is NFC-normalized and case-folded. macOS may store file
names as NFD while links typed in Obsidian are NFC, so `Cà phê` can show up
in two byte forms; keys make them equal. Display strings keep their original
form (but NFC).
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def key(s: str) -> str:
    """Lookup key: NFC + case-fold, surrounding whitespace removed."""
    return nfc(nfc(s).strip().casefold())


def plain(s: str) -> str:
    """Search form: case-folded, accents removed, đ -> d, so "ca phe" finds "Cà phê".

    For matching what a person types, never for resolving links: "Cà" and "Ca"
    are different notes, but either should find both.
    """
    s = unicodedata.normalize("NFD", s.casefold()).replace("đ", "d")
    return "".join(ch for ch in s if not unicodedata.combining(ch)).strip()


def words(s: str) -> list[str]:
    """The query's words in search form, for matching them in any order."""
    return plain(s).split()


@dataclass(frozen=True)
class LinkTarget:
    target: str  # note name or path, before any |, # or ^
    subpath: str | None  # "Heading", "^blockid", or None
    display: str | None  # text after |, or None


def parse_link_inner(inner: str) -> LinkTarget:
    """Parse the text between `[[` and `]]`.

    `X`, `X|text`, `X#Heading`, `X#^id|text`, `#^id` (same-note link, target "").
    A `\\|` (escaped pipe, used inside tables) counts as the display separator.
    """
    inner = nfc(inner).replace("\\|", "|")
    target_part, sep, display = inner.partition("|")
    display_text = display.strip() if sep else None

    cut = len(target_part)
    for ch in ("#", "^"):
        i = target_part.find(ch)
        if i != -1:
            cut = min(cut, i)
    target = target_part[:cut].strip()
    rest = target_part[cut:].strip()
    subpath = rest.lstrip("#").strip() or None

    if target.lower().endswith(".md"):
        target = target[:-3]
    return LinkTarget(target=target, subpath=subpath, display=display_text or None)


def note_title(path: str) -> str:
    """Title of a note: file name without `.md`."""
    name = path.rsplit("/", 1)[-1]
    return name[:-3] if name.lower().endswith(".md") else name


def relation_type(rel_key: str) -> str:
    """`belong-to` -> `BELONG_TO`."""
    return rel_key.strip().upper().replace("-", "_")


def relation_name(edge_type: str) -> str:
    """`BELONG_TO` -> `belong-to`, as the vault writes it."""
    return edge_type.lower().replace("_", "-")
