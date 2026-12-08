"""What the routes share: settings, the Neo4j client, and the lazily loaded embedder."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any, TypeVar
from dataclasses import dataclass, field

from fastapi import Request

from vaultgraph.config import Settings
from vaultgraph.embed.embedder import Embedder
from vaultgraph.graph.client import GraphClient

T = TypeVar("T")

# Fail fast when Neo4j is down: the API answers 503 at once instead of retrying.
DRIVER_OPTIONS = {"connection_timeout": 3.0, "max_transaction_retry_time": 1.0, "connection_acquisition_timeout": 5.0}


def default_embedder(settings: Settings) -> Embedder:
    from vaultgraph.embed.backends import make_embedder

    return make_embedder(settings)


@dataclass
class AppState:
    settings: Settings
    client: GraphClient
    embedder_factory: Callable[[Settings], Embedder] = default_embedder
    embedder_loaded: bool = False  # set after the first vector search succeeds
    _embedder: Embedder | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)
    # Held while a query is embedded: the model loads once and isn't used by two threads at once.
    search_lock: threading.Lock = field(default_factory=threading.Lock)
    # Results that take seconds to compute (the missing links), by name: (graph stamp, value).
    _cache: dict[str, tuple[str, Any]] = field(default_factory=dict)
    # Held while one is computed, so requests arriving together compute it once. Reentrant:
    # computing one cached value may read another (the missing links read the all-pairs pass).
    _cache_lock: threading.RLock = field(default_factory=threading.RLock)

    def cached(self, name: str, stamp: str, compute: Callable[[], T]) -> T:
        """The value cached under `name` for this graph stamp, computed when the stamp has changed."""
        with self._cache_lock:
            hit = self._cache.get(name)
            if hit is not None and hit[0] == stamp:
                return hit[1]
            value = compute()
            self._cache[name] = (stamp, value)
            return value

    def embedder(self) -> Embedder:
        """One embedder for the process, created on the first vector search."""
        with self._lock:
            if self._embedder is None:
                self._embedder = self.embedder_factory(self.settings)
            return self._embedder


def state(request: Request) -> AppState:
    return request.app.state.vaultgraph


def client(request: Request) -> GraphClient:
    return state(request).client
