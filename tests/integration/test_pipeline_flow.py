"""`vaultgraph pipeline`: sync then embed, on a throwaway Neo4j with a FakeBackend."""

from __future__ import annotations

import pytest

from tests.fakes import fake_embedder, word_count
from tests.integration.test_graph_build import edit, sync
from vaultgraph.ingestion import flow
from vaultgraph.ingestion import embed as embed_runner
from vaultgraph.embedding.embedder import BackendUnavailable
from vaultgraph.ingestion import sync as sync_runner

pytestmark = pytest.mark.integration

DIMS = 32


@pytest.fixture(autouse=True)
def no_vector_index(db):
    db.execute_query("DROP INDEX chunk_embedding IF EXISTS")


def run(settings, embedder=None, **kw) -> flow.FlowResult:
    e = embedder or fake_embedder(DIMS)
    return flow.run(settings, lambda: (e, word_count), **kw)


def chunk_count(db) -> int:
    return db.execute_query("MATCH (c:Chunk) RETURN count(c) AS n").records[0]["n"]


def test_pipeline_syncs_and_embeds_without_parsing_twice(vault_settings, db, monkeypatch):
    reads = []
    real = embed_runner.parse_file
    monkeypatch.setattr(embed_runner, "parse_file", lambda f, s: reads.append(f.path) or real(f, s))
    result = run(vault_settings)
    assert result.ok and result.sync.load.upserted > 0
    assert result.embed.chunks["total in Neo4j"] == chunk_count(db) > 0
    assert reads == []  # every changed note came parsed from sync
    assert result.embed.notes["taken from sync"] == result.embed.notes["changed"]
    text = (vault_settings.output_dir / "pipeline-run.md").read_text()
    assert "| sync |" in text and "| embed |" in text


def test_second_pipeline_changes_nothing(vault_settings, db):
    run(vault_settings)
    e = fake_embedder(DIMS)
    result = run(vault_settings, e)
    assert result.sync.load.upserted == 0
    assert result.embed.notes["changed"] == 0 and e.backend.calls == []


def test_pipeline_catches_up_notes_synced_without_embed(vault_settings, db, monkeypatch):
    run(vault_settings)
    path = "Evergreen/Photosynthesis.md"
    edit(vault_settings.vault.path / path, "light", "sunlight")
    sync(vault_settings)  # synced, never embedded
    reads = []
    real = embed_runner.parse_file
    monkeypatch.setattr(embed_runner, "parse_file", lambda f, s: reads.append(f.path) or real(f, s))
    result = run(vault_settings)
    assert result.sync.load.upserted == 0  # nothing new for sync
    assert result.embed.notes["changed"] == 1
    assert reads == [path]  # not parsed by this sync, so read from its file


def test_embed_failure_keeps_the_synced_graph(vault_settings, db):
    def broken():
        raise BackendUnavailable("model folder is incomplete")

    result = flow.run(vault_settings, broken)
    assert not result.ok and "incomplete" in result.embed_error
    assert result.sync.load.upserted > 0 and chunk_count(db) == 0
    assert "failed: model folder is incomplete" in (vault_settings.output_dir / "pipeline-run.md").read_text()
    assert run(vault_settings).embed.chunks["total in Neo4j"] > 0  # the next run catches up


def test_delete_guard_stops_before_embedding(vault_settings, db):
    run(vault_settings)
    before = chunk_count(db)
    for f in list((vault_settings.vault.path / "Evergreen").glob("*.md")):
        f.unlink()
    called = []
    with pytest.raises(sync_runner.DeleteGuardStop):
        flow.run(vault_settings, lambda: called.append(1) or (fake_embedder(DIMS), word_count))
    assert called == []  # the embedder is never even built
    assert chunk_count(db) == before
