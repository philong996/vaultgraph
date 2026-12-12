"""Orphans: notes with no link in or out."""

from __future__ import annotations

from pydantic import BaseModel

from vaultgraph.features.common import Rows
from vaultgraph.graph.client import GraphClient


class OrphanRow(BaseModel):
    path: str
    label: str | None
    subtype: str | None
    words: int
    empty: bool


def orphans(client: GraphClient, include_empty: bool = True) -> Rows:
    rows = client.run_named("orphans/notes")
    return rows if include_empty else [r for r in rows if not r["empty"]]
