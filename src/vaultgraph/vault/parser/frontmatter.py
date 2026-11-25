"""YAML frontmatter: split it from the body and read aliases, tags, link fields."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

import frontmatter as fm_lib
import yaml

from vaultgraph.models.domain import FrontmatterLink, FrontmatterRel
from vaultgraph.text import nfc, parse_link_inner

WIKILINK_RE = re.compile(r"\[\[([^\[\]]+?)\]\]")
_FM_BLOCK_RE = re.compile(r"\A---[ \t]*\n(.*?\n)?---[ \t]*(?:\n|\Z)", re.DOTALL)


def split(text: str) -> tuple[dict[str, Any], str, list[str]]:
    """Return (frontmatter, body, errors). Bad YAML yields an empty dict and an error."""
    match = _FM_BLOCK_RE.match(text)
    if not match:
        return {}, text, []
    body = text[match.end():]
    try:
        post = fm_lib.loads(text)
        data = post.metadata
    except yaml.YAMLError as e:
        return {}, body, [f"frontmatter: {type(e).__name__}: {str(e).splitlines()[0]}"]
    if not isinstance(data, dict):
        return {}, body, ["frontmatter: not a mapping"]
    return to_json_safe(data), body, []


def to_json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json_safe(v) for v in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, str):
        return nfc(value)
    return value


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value if v is not None and str(v).strip()]
    return [str(value)] if str(value).strip() else []


def aliases(data: dict[str, Any]) -> list[str]:
    return [nfc(a.strip()) for a in _as_str_list(data.get("aliases") or data.get("alias"))]


def tags(data: dict[str, Any]) -> list[str]:
    raw = data.get("tags") or data.get("tag")
    items: list[str] = []
    for v in _as_str_list(raw):
        # "a, b" and "a b" are both valid tag strings in Obsidian.
        items.extend(t for t in re.split(r"[,\s]+", v) if t)
    return [nfc(t.lstrip("#")) for t in items]


def links(data: dict[str, Any], fields: dict[str, FrontmatterRel]) -> list[FrontmatterLink]:
    """Wikilinks in the given fields, each tagged with the edge type its field produces."""
    out: list[FrontmatterLink] = []
    for name, rel in fields.items():
        for value in _as_str_list(data.get(name)):
            for m in WIKILINK_RE.finditer(value):
                t = parse_link_inner(m.group(1))
                if t.target:
                    out.append(FrontmatterLink(field=name, rel=rel, target=t.target, display=t.display))
    return out
