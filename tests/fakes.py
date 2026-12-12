"""Test doubles for the embedding code: no torch, no model, no network."""

from __future__ import annotations

import hashlib
import re

from vaultgraph.embedding.embedder import Embedder

WORD = re.compile(r"\w+")


def word_count(text: str) -> int:
    """A stand-in token counter: one token per whitespace-separated word."""
    return len(text.split())


class FakeBackend:
    """Bag of words hashed into `dimensions` buckets: deterministic, and texts that
    share words are close, so search tests can find the chunk a query repeats."""

    def __init__(self, dimensions: int = 32, model_id: str = "fake:bow", max_input_tokens: int = 1024):
        self.dimensions = dimensions
        self.model_id = model_id
        self.max_input_tokens = max_input_tokens
        self.calls: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [self._vector(t) for t in texts]

    def _vector(self, text: str) -> list[float]:
        v = [0.0] * self.dimensions
        for w in WORD.findall(text.lower()):
            v[int(hashlib.sha256(w.encode()).hexdigest(), 16) % self.dimensions] += 1.0
        if not any(v):
            v[0] = 1.0
        return v

    @property
    def embedded(self) -> list[str]:
        return [t for call in self.calls for t in call]


def fake_embedder(dimensions: int = 32, model_id: str = "fake:bow", instruction: str = "Query: ", batch_size: int = 4) -> Embedder:
    return Embedder(FakeBackend(dimensions, model_id), dimensions, instruction, batch_size)
