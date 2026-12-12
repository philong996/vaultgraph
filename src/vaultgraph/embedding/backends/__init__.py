"""The one place that knows which embedding backends exist.

Adding a backend: a module here with a class that satisfies `Backend`, one
branch below, its name in `EmbeddingConfig.backend`, and its config block.
"""

from __future__ import annotations

from vaultgraph.config import Settings
from vaultgraph.embedding.embedder import Embedder


def make_embedder(settings: Settings) -> Embedder:
    cfg = settings.embedding
    if cfg.backend == "local":
        from vaultgraph.embedding.backends.local import LocalBackend

        backend = LocalBackend(cfg.local, batch_size=cfg.batch_size)
    else:  # config validation only accepts known backends
        raise ValueError(f"unknown embedding backend: {cfg.backend}")
    return Embedder(backend, cfg.dimensions, cfg.query_instruction, cfg.batch_size)
