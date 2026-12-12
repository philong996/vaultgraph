"""Entity-specific frontmatter: the properties each note entity adds to
`:Note`, and the frontmatter fields that become edges (configured in
`relations.frontmatter_edges`).

Fields not read for the note's entity, or not read for its subtype, are
reported in `unknown_frontmatter`, so new fields get noticed and added
deliberately (see docs/graph-design.md).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from vaultgraph.config import FrontmatterEdge
from vaultgraph.models.domain import FrontmatterLink, NoteLabel
from vaultgraph.text import parse_link_inner
from vaultgraph.ingestion.parser import frontmatter
from vaultgraph.ingestion.parser.frontmatter import WIKILINK_RE

# Read for every entity (shared `:Note` properties).
COMMON_FIELDS = {"aliases", "alias", "tags", "tag"}

# Read per entity as node properties. Fields that become edges come from config.
ENTITY_FIELDS: dict[NoteLabel, set[str]] = {
    "Evergreen": set(),
    "Literature": {"title", "source", "published_year", "status"},
    "Reference": {"date", "change_type", "scale", "years", "occupation", "year_of_birth", "year_of_death"},
    "Artifact": {"active", "years"},
}

# Fields that apply to some subtypes only (the "Applies to" column), as
# (fields, subtypes) groups. On a note with another subtype they are not read.
# A note with no subtype reads them, since there is nothing to check against.
SUBTYPE_FIELDS: dict[NoteLabel, list[tuple[set[str], set[str]]]] = {
    "Reference": [
        ({"date", "change_type", "scale", "years"}, {"event"}),
        ({"occupation", "year_of_birth", "year_of_death"}, {"people"}),
    ],
    "Artifact": [({"active", "years"}, {"project"})],
}

@dataclass
class EntityFields:
    props: dict[str, Any] = field(default_factory=dict)  # entity-specific node properties
    links: list[FrontmatterLink] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)  # frontmatter keys not read


def applies(subtype: str | None, subtypes: set[str] | list[str]) -> bool:
    """A note with no subtype reads every field, since there is nothing to check against."""
    return subtype is None or not subtypes or subtype in subtypes


def edge_fields(label: NoteLabel, subtype: str | None, edges: list[FrontmatterEdge]) -> dict[str, str]:
    """Frontmatter field -> relationship type, for the edges read on this note."""
    return {e.field: e.type for e in edges if e.entity == label and applies(subtype, e.subtypes)}


def known_fields(label: NoteLabel, subtype: str | None, edges: list[FrontmatterEdge] = ()) -> set[str]:
    fields = COMMON_FIELDS | ENTITY_FIELDS[label]
    for restricted, subtypes in SUBTYPE_FIELDS.get(label, []):
        if not applies(subtype, subtypes):
            fields -= restricted
    return fields | set(edge_fields(label, subtype, list(edges)))


_YEAR_RE = re.compile(r"^\s*(\d{4})\s*$")
_SIGNED_YEAR_RE = re.compile(r"^\s*(-?\d{1,4})\s*$")  # a birth or death year; negative is BCE


def _str(value: Any) -> str | None:
    if value is None or isinstance(value, (list, dict)):
        return None
    s = str(value).strip()
    return s or None


def _key(value: Any) -> str | None:
    s = _str(value)
    return s.lower() if s else None


def _int(value: Any, name: str, errors: list[str]) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        errors.append(f"{name}: not an integer: {value!r}")
        return None
    try:
        return int(str(value).strip())
    except ValueError:
        errors.append(f"{name}: not an integer: {value!r}")
        return None


def _bool(value: Any, name: str, errors: list[str]) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in {"true", "yes"}:
        return True
    if s in {"false", "no"}:
        return False
    errors.append(f"{name}: not a boolean: {value!r}")
    return None


def _year(value: Any, name: str, errors: list[str]) -> int | None:
    """One year, written plainly (`1844`, `-600` for 600 BCE) or as a year wikilink (`[[1844]]`)."""
    if value is None or value == "" or isinstance(value, (list, dict, bool)):
        if value not in (None, ""):
            errors.append(f"{name}: not a year: {value!r}")
        return None
    s = str(value)
    m = WIKILINK_RE.search(s)
    text = parse_link_inner(m.group(1)).target if m else s
    y = _SIGNED_YEAR_RE.match(text)
    if not y:
        errors.append(f"{name}: not a year: {text!r}")
        return None
    return int(y.group(1))


def _strs(value: Any) -> list[str]:
    """A list of short texts, written as a YAML list or a single value; blanks dropped."""
    items = value if isinstance(value, list) else [value]
    return [s for s in (_str(i) for i in items) if s]


def _years(value: Any, errors: list[str]) -> list[int]:
    """`years` is written as year wikilinks (`[[2019]]`) or plain years."""
    items = value if isinstance(value, list) else [value]
    out: list[int] = []
    for item in items:
        if item is None or item == "":
            continue
        s = str(item)
        texts = [parse_link_inner(m.group(1)).target for m in WIKILINK_RE.finditer(s)] or [s]
        for t in texts:
            m = _YEAR_RE.match(t)
            if m:
                out.append(int(m.group(1)))
            else:
                errors.append(f"years: not a year: {t!r}")
    return sorted(set(out))


def extract(
    label: NoteLabel,
    subtype: str | None,
    fm: dict[str, Any],
    errors: list[str],
    edges: list[FrontmatterEdge] = (),
) -> EntityFields:
    """Entity properties, frontmatter edges, and unknown keys for one note.
    Bad values are skipped and reported in `errors`."""
    edges = list(edges)
    known = known_fields(label, subtype, edges)
    out = EntityFields(unknown=sorted(k for k in fm if k not in known))
    read = {k: v for k, v in fm.items() if k in known}

    if label == "Literature":
        out.props = {
            "source_title": _str(read.get("title")),
            "source_url": _str(read.get("source")),
            "published_year": _int(read.get("published_year"), "published_year", errors),
            "status": _key(read.get("status")),
        }
    elif label == "Reference":
        out.props = {
            "date": _str(read.get("date")),
            "change_type": _key(read.get("change_type")),
            "scale": _key(read.get("scale")),
            "years": _years(read.get("years"), errors),
            "occupation": _strs(read.get("occupation")),
            "year_of_birth": _year(read.get("year_of_birth"), "year_of_birth", errors),
            "year_of_death": _year(read.get("year_of_death"), "year_of_death", errors),
        }
    elif label == "Artifact":
        out.props = {
            "active": _bool(read.get("active"), "active", errors),
            "years": _years(read.get("years"), errors),
        }
    elif subtype is None:
        errors.append("subtype: Evergreen note has no #evergreen/<subtype> tag")

    out.links = frontmatter.links(read, edge_fields(label, subtype, edges))
    return out
