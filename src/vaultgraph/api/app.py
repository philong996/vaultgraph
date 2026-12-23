"""The FastAPI app: one Neo4j client for the process, a Host check, CORS for the
web app's origin, and errors as `{"detail": ...}`. Read-only: every route is a GET.
See docs/backend.md.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from neo4j.exceptions import AuthError, ServiceUnavailable, SessionExpired
from starlette.middleware.base import BaseHTTPMiddleware

from vaultgraph.api.models import Root
from vaultgraph.api.routes import (
    bridge_notes, compass, edges, find, graph_health, health, hierarchy, hubs, inference, linked_notes, missing_links, most_wanted, neighbourhood, note,
    open_questions, orphans, reading_gap, relationship, search, topic_clusters, topic_map,
)
from vaultgraph.config import Settings
from vaultgraph.embedding.embedder import EmbedError, Embedder
from vaultgraph.graph.client import GraphClient
from vaultgraph.runtime import Runtime, default_embedder, read_only_client
from vaultgraph.features import missing_links as ml

HOST = "127.0.0.1"


def allowed_hosts(port: int) -> set[str]:
    return {f"127.0.0.1:{port}", f"localhost:{port}"}


class HostCheck(BaseHTTPMiddleware):
    """Reject a Host header other than this server's own, against DNS rebinding."""

    def __init__(self, app, port: int):
        super().__init__(app)
        self.hosts = allowed_hosts(port)

    async def dispatch(self, request: Request, call_next):
        if request.headers.get("host", "") not in self.hosts:
            return JSONResponse({"detail": "Host not allowed: the API answers only on 127.0.0.1"}, status_code=400)
        return await call_next(request)


def create_app(
    settings: Settings,
    port: int | None = None,
    embedder_factory: Callable[[Settings], Embedder] = default_embedder,
    client: GraphClient | None = None,
) -> FastAPI:
    port = port or settings.api.port

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        g = client or read_only_client(settings)
        rt = app.state.vaultgraph = Runtime(settings=settings, client=g, embedder_factory=embedder_factory)
        try:
            yield
        finally:
            rt.close()
            if client is None:
                g.close()

    app = FastAPI(
        title="vaultgraph",
        version="0.1.0",
        summary="Read-only API over the Obsidian vault graph",
        lifespan=lifespan,
    )
    # Added last runs first: CORS wraps the Host check, so a rejected host still gets CORS headers.
    app.add_middleware(HostCheck, port=port)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api.cors_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
        allow_credentials=False,
    )

    def unavailable(request: Request, exc: Exception) -> JSONResponse:
        detail = f"Neo4j is not reachable at {settings.neo4j.uri} ({type(exc).__name__}): start it with `make up`"
        return JSONResponse({"detail": detail}, status_code=503)

    for exc in (ServiceUnavailable, SessionExpired, AuthError):
        app.add_exception_handler(exc, unavailable)

    @app.exception_handler(ml.NoIndex)
    def no_index(request: Request, exc: ml.NoIndex) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(ml.NotFound)
    def not_found(request: Request, exc: ml.NotFound) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(EmbedError)
    def embed_error(request: Request, exc: EmbedError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=503)

    @app.exception_handler(ImportError)
    def missing_extra(request: Request, exc: ImportError) -> JSONResponse:
        return JSONResponse({"detail": "install the embed extra: uv sync --extra embed"}, status_code=503)

    @app.get("/", response_model=Root, include_in_schema=False)
    def root() -> Root:
        web = settings.api.cors_origins[0] if settings.api.cors_origins else None
        return Root(api="/api", docs="/docs", web=web)

    for module in (
        health, graph_health, most_wanted, orphans, reading_gap, open_questions, hubs, hierarchy, inference,
        find, note, compass, linked_notes, neighbourhood, edges, search, missing_links, relationship, topic_clusters, topic_map,
        bridge_notes,
    ):
        app.include_router(module.router, prefix="/api")
    return app
