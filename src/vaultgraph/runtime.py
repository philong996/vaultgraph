"""What a long-running interface holds for its process: settings, a read-only Neo4j
client, the embedding model loaded on first use and dropped after
`embedding.unload_idle_minutes` without a search, and results cached by graph stamp.
The API and the MCP server each build one.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from vaultgraph.config import Settings
from vaultgraph.embedding.embedder import Embedder
from vaultgraph.graph.client import GraphClient
from vaultgraph.models.domain import NoteLabel
from vaultgraph.models.lexical import ChunkHit

T = TypeVar("T")

log = logging.getLogger(__name__)

# Fail fast when Neo4j is down: a call answers "Neo4j is down" at once instead of retrying.
DRIVER_OPTIONS = {"connection_timeout": 3.0, "max_transaction_retry_time": 1.0, "connection_acquisition_timeout": 5.0}


def default_embedder(settings: Settings) -> Embedder:
    from vaultgraph.embedding.backends import make_embedder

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
    embedder_loaded: bool = False  # true while the model is loaded: after a search, until it is unloaded
    _embedder: Embedder | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)
    # Held while a query is embedded, and while the model is unloaded: the model loads once,
    # isn't used by two threads at once, and is never dropped under a search. Taken before _lock.
    search_lock: threading.Lock = field(default_factory=threading.Lock)
    _last_search: float = 0.0  # time.monotonic() of the last search by meaning
    _unload_timer: threading.Timer | None = None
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

    def search_chunks(
        self, query: str, limit: int, type: NoteLabel | None = None, subtype: str | None = None,
    ) -> list[ChunkHit]:
        """Search by meaning with the process's embedder, one query at a time; `type` and
        `subtype` keep one kind of note."""
        from vaultgraph.features.search import search_chunks

        with self.search_lock:
            hits = search_chunks(self.client, self.embedder(), query, limit, type=type, subtype=subtype)
            self.embedder_loaded = True
            self._last_search = time.monotonic()
            self._schedule_unload(self._idle_seconds())
        return hits

    def _idle_seconds(self) -> float:
        return self.settings.embedding.unload_idle_minutes * 60

    def _schedule_unload(self, delay: float) -> None:
        """Check for idleness after `delay` seconds, unless a check is already waiting.
        Called with search_lock held."""
        if delay <= 0 or (self._unload_timer is not None and self._unload_timer.is_alive()):
            return
        timer = threading.Timer(delay, self._unload_if_idle)
        timer.daemon = True  # never keeps a stopping server alive
        self._unload_timer = timer
        timer.start()

    def _unload_if_idle(self) -> None:
        """Drop the model if nothing has searched for unload_idle_minutes; otherwise check
        again when that time is up, counted from the last search."""
        idle = self._idle_seconds()
        with self.search_lock:
            self._unload_timer = None
            waited = time.monotonic() - self._last_search
            if waited < idle:
                self._schedule_unload(idle - waited)
                return
            self._unload_embedder()
        log.info("embedding model unloaded after %g minutes without a search", idle / 60)

    def _unload_embedder(self) -> None:
        """Drop the embedder and free its memory; the next search loads it again.
        Called with search_lock held, so no search is using the model."""
        with self._lock:
            embedder, self._embedder = self._embedder, None
            self.embedder_loaded = False
        if embedder is not None:
            embedder.close()

    def close(self) -> None:
        """Stop the idle check and free the model, when the server stops."""
        with self.search_lock:
            if self._unload_timer is not None:
                self._unload_timer.cancel()
                self._unload_timer = None
            self._unload_embedder()
