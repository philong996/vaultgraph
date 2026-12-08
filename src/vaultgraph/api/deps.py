"""FastAPI glue: the routes reach the process's `Runtime` through the request."""

from __future__ import annotations

from fastapi import Request

from vaultgraph.graph.client import GraphClient
from vaultgraph.runtime import Runtime


def state(request: Request) -> Runtime:
    return request.app.state.vaultgraph


def client(request: Request) -> GraphClient:
    return state(request).client
