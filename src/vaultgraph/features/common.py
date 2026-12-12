"""Records and helpers several features share: a reference to a note, a note at the
other end of an edge, and query rows."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from vaultgraph.models.domain import LINKS_TO

Rows = list[dict[str, Any]]


class NoteRef(BaseModel):
    path: str
    title: str
    label: str | None = None
    subtype: str | None = None


class EdgeNote(BaseModel):
    path: str
    title: str
    label: str | None = None
    subtype: str | None = None
    count: int | None = None  # LINKS_TO only: how many times the link is written


def native(v: Any) -> Any:
    """Neo4j temporal values to Python ones; everything else unchanged."""
    return v.to_native() if hasattr(v, "to_native") else v


def ref_of(r: dict[str, Any]) -> NoteRef:
    return NoteRef(path=r["path"], title=r["title"], label=r.get("label"), subtype=r.get("subtype"))


def edge_note(r: dict[str, Any]) -> EdgeNote:
    return EdgeNote(path=r["path"], title=r["title"], label=r.get("label"), subtype=r.get("subtype"),
                    count=r.get("count") if r["type"] == LINKS_TO else None)
