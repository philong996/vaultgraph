"""The embedder interface (principle 5 in docs/architecture.md).

A `Backend` only turns texts into raw vectors. `Embedder` wraps one backend and
does what every backend shares: the query instruction, batching, the checks, and
normalization. The rest of the code only uses `Embedder`, built by
`embedding.backends.make_embedder`.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Protocol


class EmbedError(RuntimeError):
    """Base for the errors `vaultgraph embed` and `search` report and exit 1 on."""


class BackendUnavailable(EmbedError):
    """The backend can't start, e.g. an incomplete model folder."""


class EmbeddingFailed(EmbedError):
    """A backend returned something that isn't a usable vector."""


class Backend(Protocol):
    model_id: str  # stored on chunks, e.g. "local:Qwen3-Embedding-0.6B"
    max_input_tokens: int  # longest input the backend accepts without cutting it

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Raw vectors, one per text, in input order."""
        ...

    # Optional: `close()`, to free what the backend holds (a loaded model). Embedder.close
    # calls it when the backend has one.


class Embedder:
    def __init__(self, backend: Backend, dimensions: int, query_instruction: str, batch_size: int = 16):
        self.backend = backend
        self.dimensions = dimensions
        self.query_instruction = query_instruction
        self.batch_size = batch_size

    @property
    def model_id(self) -> str:
        return self.backend.model_id

    @property
    def max_input_tokens(self) -> int:
        return self.backend.max_input_tokens

    def embed_documents(
        self, texts: list[str], progress: Callable[[int], None] | None = None
    ) -> list[list[float]]:
        """Texts as given, no instruction. `progress` gets the number done after each batch.

        Batches are made of texts of similar length, so a batch isn't padded to one
        long text; the vectors come back in input order."""
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out: list[list[float] | None] = [None] * len(texts)
        for start in range(0, len(order), self.batch_size):
            idx = order[start : start + self.batch_size]
            for i, v in zip(idx, self._embed([texts[i] for i in idx]), strict=True):
                out[i] = v
            if progress:
                progress(min(start + self.batch_size, len(texts)))
        return out  # type: ignore[return-value]

    def close(self) -> None:
        """Free what the backend holds, if it holds anything."""
        close = getattr(self.backend, "close", None)
        if close is not None:
            close()

    def embed_query(self, text: str) -> list[float]:
        return self._embed([self.query_instruction + text])[0]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self.backend.embed(texts)
        if len(vectors) != len(texts):
            raise EmbeddingFailed(f"{self.model_id} returned {len(vectors)} vectors for {len(texts)} texts")
        return [self._check(list(map(float, v))) for v in vectors]

    def _check(self, v: list[float]) -> list[float]:
        if len(v) != self.dimensions:
            raise EmbeddingFailed(
                f"{self.model_id} returned {len(v)} dimensions, embedding.dimensions is {self.dimensions}"
            )
        if any(math.isnan(x) or math.isinf(x) for x in v):
            raise EmbeddingFailed(f"{self.model_id} returned a vector with NaN or infinite values")
        norm = math.sqrt(sum(x * x for x in v))
        if norm == 0:
            raise EmbeddingFailed(f"{self.model_id} returned a zero vector")
        return [x / norm for x in v]
