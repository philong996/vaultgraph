"""Orphans: notes with no link in or out."""

from __future__ import annotations

from pydantic import BaseModel

from vaultgraph.features.common import Rows, kind
from vaultgraph.graph.client import GraphClient
from vaultgraph.models.domain import NoteLabel


class OrphanRow(BaseModel):
    path: str
    label: str | None
    subtype: str | None
    words: int
    empty: bool


def orphans(
    client: GraphClient, include_empty: bool = True, type: NoteLabel | None = None, subtype: str | None = None,
) -> Rows:
    """The orphans, of one type and subtype when given."""
    rows = client.run_named("orphans/notes", **kind(type, subtype))
    return rows if include_empty else [r for r in rows if not r["empty"]]
