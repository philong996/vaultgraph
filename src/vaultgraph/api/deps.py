"""FastAPI glue: the routes reach the process's `Runtime` through the request, and the
query parameters several routes share."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query, Request

from vaultgraph.graph.client import GraphClient
from vaultgraph.models.domain import NoteLabel
from vaultgraph.runtime import Runtime

# Keep one kind of note; left out, every kind.
TypeParam = Annotated[NoteLabel | None, Query(description="Only notes of this type")]
SubtypeParam = Annotated[str | None, Query(description="Only notes of this subtype, any case")]


def state(request: Request) -> Runtime:
    return request.app.state.vaultgraph


def client(request: Request) -> GraphClient:
    return state(request).client
