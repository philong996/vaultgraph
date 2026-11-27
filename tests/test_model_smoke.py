"""The real local model (specs/03-embedding-chunks/spec.md, Tests). Run with `uv run pytest -m model`.

Skipped when the model folder is incomplete or the `embed` extra isn't installed.
"""

from __future__ import annotations

import math

import pytest

from vaultgraph.embed.backends import make_embedder
from vaultgraph.embed.backends.local import missing_files
from vaultgraph.embed.tokens import TokenCounter

pytestmark = pytest.mark.model


@pytest.fixture(scope="module")
def embedder(settings):
    pytest.importorskip("sentence_transformers")
    if missing_files(settings.embedding.local.path):
        pytest.skip(f"model folder incomplete: {settings.embedding.local.path}")
    return make_embedder(settings)


def cos(a, b):
    return sum(x * y for x, y in zip(a, b))


def test_vectors_have_the_configured_size_and_unit_length(embedder, settings):
    v = embedder.embed_documents(["Tham ái - Tanha > Notes\n\nTham ái là sự khao khát."])[0]
    assert len(v) == settings.embedding.dimensions == 1024
    assert math.isclose(math.sqrt(sum(x * x for x in v)), 1.0, rel_tol=1e-5)
    assert embedder.backend.device in {"mps", "cpu"}


def test_a_vietnamese_sentence_is_closest_to_its_english_translation(embedder):
    vi, en, other = embedder.embed_documents([
        "Cây tre uốn cong trước gió nhưng không gãy.",
        "Bamboo bends in the wind but does not break.",
        "The invoice is due at the end of the month.",
    ])
    assert cos(vi, en) > cos(vi, other)
    assert cos(vi, en) > cos(en, other)


def test_a_query_finds_the_passage_that_answers_it(embedder):
    q = embedder.embed_query("Why does a Phin filter make coffee slowly?")
    right, wrong = embedder.embed_documents([
        "Cà phê phin > Notes\n\nThe phin drips hot water through tightly packed grounds, so brewing takes minutes.",
        "Crop rotation > Notes\n\nChanging crops each season keeps the soil healthy.",
    ])
    assert cos(q, right) > cos(q, wrong)


def test_batched_and_single_vectors_match(embedder):
    texts = ["short", "a somewhat longer text so the batch needs padding"]
    batched = embedder.embed_documents(texts)
    single = [embedder.embed_documents([t])[0] for t in texts]
    for b, s in zip(batched, single):
        assert cos(b, s) > 0.9999


def test_the_token_counter_uses_the_model_tokenizer(settings):
    pytest.importorskip("tokenizers")
    count = TokenCounter(settings.chunking.tokenizer)
    assert count("craving for sense pleasure") < count("tham ái đối với dục lạc và sự khao khát")
