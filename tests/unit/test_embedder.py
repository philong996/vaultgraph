"""Embedder wrapper, backend factory, and embed config (specs/03-embedding-chunks/spec.md, Embedder)."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from tests.fakes import FakeBackend
from vaultgraph.config import EmbeddingConfig, PROJECT_ROOT, Settings
from vaultgraph.embed.backends import make_embedder
from vaultgraph.embed.embedder import Embedder, EmbeddingFailed


class Returns:
    """A backend returning fixed vectors."""

    model_id = "fake:fixed"
    max_input_tokens = 1024

    def __init__(self, vectors):
        self.vectors = vectors

    def embed(self, texts):
        return self.vectors[: len(texts)]


def test_instruction_is_added_to_queries_only():
    backend = FakeBackend(8)
    e = Embedder(backend, 8, "Instruct: find\nQuery: ")
    e.embed_documents(["chunk text"])
    e.embed_query("my question")
    assert backend.embedded == ["chunk text", "Instruct: find\nQuery: my question"]


def test_vectors_come_back_normalized():
    e = Embedder(Returns([[3.0, 4.0]]), 2, "")
    assert e.embed_documents(["a"]) == [[0.6, 0.8]]
    v = Embedder(FakeBackend(16), 16, "").embed_query("several words here")
    assert math.isclose(sum(x * x for x in v), 1.0)


@pytest.mark.parametrize("vector, message", [
    ([1.0, 2.0, 3.0], "3 dimensions"),
    ([1.0, float("nan")], "NaN"),
    ([0.0, 0.0], "zero vector"),
])
def test_bad_vectors_stop_with_an_error(vector, message):
    with pytest.raises(EmbeddingFailed, match=message):
        Embedder(Returns([vector]), 2, "").embed_documents(["a"])


def test_a_missing_vector_stops():
    with pytest.raises(EmbeddingFailed, match="1 vectors for 2 texts"):
        Embedder(Returns([[1.0, 0.0]]), 2, "").embed_documents(["a", "b"])


def test_batches_follow_batch_size_and_report_progress():
    backend = FakeBackend(8)
    done = []
    out = Embedder(backend, 8, "", batch_size=3).embed_documents([f"t{i}" for i in range(7)], progress=done.append)
    assert [len(c) for c in backend.calls] == [3, 3, 1]
    assert done == [3, 6, 7]
    assert len(out) == 7


def test_make_embedder_builds_the_local_backend_without_loading_it(settings):
    e = make_embedder(settings)
    assert e.model_id == "local:Qwen3-Embedding-0.6B"
    assert e.dimensions == settings.embedding.dimensions
    assert e.max_input_tokens == 1024
    assert e.backend._model is None  # loads on the first embed call only


def test_unknown_backend_fails_at_config_load():
    with pytest.raises(ValidationError):
        EmbeddingConfig.model_validate({"backend": "openai"})


def test_blocks_of_other_backends_are_ignored():
    cfg = EmbeddingConfig.model_validate({"backend": "local", "someservice": {"base_url": 5}})
    assert cfg.backend == "local"


def test_model_and_tokenizer_paths_are_relative_to_the_repo(settings):
    assert settings.embedding.local.path == PROJECT_ROOT / "resources/embedding_models/qwen3-embedding-0.6b"
    assert settings.chunking.tokenizer.is_absolute()
    s = Settings.model_validate({"vault": {"path": "/tmp"}, "chunking": {"tokenizer": "/abs/tok"}})
    assert str(s.chunking.tokenizer) == "/abs/tok"


def test_texts_are_batched_by_length_but_returned_in_input_order():
    backend = FakeBackend(16)
    texts = ["a b c d e f", "a", "a b c", "a b"]
    e = Embedder(backend, 16, "", batch_size=2)
    out = e.embed_documents(texts)
    assert backend.calls == [["a", "a b"], ["a b c", "a b c d e f"]]
    assert out == [e.embed_documents([t])[0] for t in texts]
