"""Records and helpers several features share: a reference to a note, a note at the
other end of an edge, query rows, the filter by note type and subtype, and the GDS checks."""

from __future__ import annotations

from typing import Any

from neo4j.exceptions import ClientError
from pydantic import BaseModel

from vaultgraph.graph.client import GraphClient, load_query
from vaultgraph.models.domain import LINKS_TO, NoteLabel

Rows = list[dict[str, Any]]

GDS_MISSING = "GDS is not installed in this Neo4j"


def gds_available(client: GraphClient) -> bool:
    try:
        client.run_cypher(load_query("gds/version"))
    except ClientError:
        return False
    return True


def drop_gds_graph(client: GraphClient, graph: str) -> None:
    """Drop a temporary in-memory GDS graph; nothing happens when it was never projected."""
    client.run_cypher(load_query("gds/drop"), graph=graph)


def kind(type: NoteLabel | None = None, subtype: str | None = None) -> dict[str, str | None]:
    """The `$type` and `$subtype` parameters of a query that keeps one kind of note, None
    meaning any. A subtype comes from a tag, so it is matched trimmed and in any case."""
    return {"type": type, "subtype": (subtype or "").strip().lower() or None}


def any_kind(k: dict[str, str | None]) -> bool:
    return k["type"] is None and k["subtype"] is None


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
