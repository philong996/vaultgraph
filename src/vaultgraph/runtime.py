"""What a long-running interface holds for its process: settings, a read-only Neo4j
client, the embedding model loaded on first use, and results cached by graph stamp.
The API and the MCP server each build one.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from vaultgraph.config import Settings
from vaultgraph.embed.embedder import Embedder
from vaultgraph.graph.client import GraphClient
from vaultgraph.models.lexical import ChunkHit

T = TypeVar("T")

# Fail fast when Neo4j is down: a call answers "Neo4j is down" at once instead of retrying.
DRIVER_OPTIONS = {"connection_timeout": 3.0, "max_transaction_retry_time": 1.0, "connection_acquisition_timeout": 5.0}


def default_embedder(settings: Settings) -> Embedder:
    from vaultgraph.embed.backends import make_embedder

    return make_embedder(settings)


def read_only_client(settings: Settings) -> GraphClient:
    """The client an interface reads through: read transactions only, short timeouts.
    The driver connects lazily, so a Neo4j that is down doesn't stop the start."""
    return GraphClient(settings.neo4j, read_only=True, **DRIVER_OPTIONS)


@dataclass
class Runtime:
    settings: Settings
    client: GraphClient
    embedder_factory: Callable[[Settings], Embedder] = default_embedder
    embedder_loaded: bool = False  # set after the first search by meaning succeeds
    _embedder: Embedder | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)
    # Held while a query is embedded: the model loads once and isn't used by two threads at once.
    search_lock: threading.Lock = field(default_factory=threading.Lock)
    # Results that take seconds to compute (the missing links), by name: (graph stamp, value).
    _cache: dict[str, tuple[str, Any]] = field(default_factory=dict)
    # Held while one is computed, so calls arriving together compute it once. Reentrant:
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
        """One embedder for the process, created on the first search by meaning."""
        with self._lock:
            if self._embedder is None:
                self._embedder = self.embedder_factory(self.settings)
            return self._embedder

    def search_chunks(self, query: str, limit: int) -> list[ChunkHit]:
        """Search by meaning with the process's embedder, one query at a time."""
        from vaultgraph.embed.search import search_chunks

        embedder = self.embedder()
        with self.search_lock:
            hits = search_chunks(self.client, embedder, query, limit)
        self.embedder_loaded = True
        return hits
