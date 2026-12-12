"""`embed` and `search` on a throwaway Neo4j with a FakeBackend."""

from __future__ import annotations

import pytest

from tests.fakes import fake_embedder, word_count
from tests.integration.test_graph_build import edit, sync, write
from vaultgraph.graph import store
from vaultgraph.ingestion import chunker
from vaultgraph.ingestion import embed as runner
from vaultgraph.features.search import NoIndex, search_chunks
from vaultgraph.graph.store import ModelMismatch
from vaultgraph.graph.client import GraphClient
from vaultgraph.text import plain

pytestmark = pytest.mark.integration

DIMS = 32


@pytest.fixture(autouse=True)
def no_vector_index(db):
    """`db` empties the data, but indexes survive between tests: start each test without the vector index."""
    db.execute_query("DROP INDEX chunk_embedding IF EXISTS")


def embed(settings, embedder=None, **kw) -> runner.EmbedReport:
    return runner.run(settings, embedder or fake_embedder(DIMS), word_count, **kw)


def chunks(db, path: str | None = None) -> list[dict]:
    q = "MATCH (c:Chunk)-[:PART_OF]->(n:Note) WHERE $p IS NULL OR n.path = $p RETURN c.uid AS uid, c.text_hash AS h, c.embedding AS v, n.path AS path ORDER BY uid"
    return [r.data() for r in db.execute_query(q, p=path).records]


def expected_chunks(settings, records) -> dict[str, list]:
    c = settings.chunking
    return {p: chunker.chunk(r, word_count, c.max_chunk_tokens, c.block_sections) for p, r in records.items()}


def test_first_embed_matches_the_chunker(vault_settings, db, records):
    sync(vault_settings)
    report = embed(vault_settings)
    expected = expected_chunks(vault_settings, records)
    stored = chunks(db)
    assert sorted(c["uid"] for c in stored) == sorted(c.uid for cs in expected.values() for c in cs)
    assert report.chunks["newly embedded"] == report.chunks["total in Neo4j"] == len(stored)
    # Exactly one PART_OF per chunk, vectors of the configured size.
    rows = db.execute_query("MATCH (c:Chunk) RETURN COUNT { (c)-[:PART_OF]->() } AS parts, size(c.embedding) AS dims").records
    assert {(r["parts"], r["dims"]) for r in rows} == {(1, DIMS)}
    with GraphClient(vault_settings.neo4j) as g:
        assert store.index_dimensions(g) == DIMS
    empty = {p for p, r in records.items() if r.node.is_empty}
    assert empty and not {c["path"] for c in stored} & empty
    assert report.notes["empty (no chunks)"] == len(empty)
    assert (vault_settings.output_dir / "embed-run.md").read_text().startswith("# Embed run")


def test_second_embed_embeds_nothing(vault_settings, db):
    sync(vault_settings)
    embed(vault_settings)
    before = chunks(db)
    e = fake_embedder(DIMS)
    report = embed(vault_settings, e)
    assert report.notes["changed"] == 0
    assert e.backend.calls == []
    assert chunks(db) == before


def test_editing_one_section_reembeds_only_that_chunk(vault_settings, db):
    path = "Evergreen/Two sections.md"
    write(vault_settings.vault.path / path,
          "---\ntags: [evergreen/concept]\n---\nPreamble line.\n# Notes\n- first point\n# Summary\n- short summary\n")
    sync(vault_settings)
    embed(vault_settings)
    before = {c["h"]: c["v"] for c in chunks(db, path)}
    assert len(before) == 3
    edit(vault_settings.vault.path / path, "- first point", "- first point, edited")
    sync(vault_settings)
    e = fake_embedder(DIMS)
    report = embed(vault_settings, e)
    assert report.notes["changed"] == 1
    assert len(e.backend.embedded) == 1 and "edited" in e.backend.embedded[0]
    after = {c["h"]: c["v"] for c in chunks(db, path)}
    kept = set(before) & set(after)
    assert len(after) == 3 and len(kept) == 2
    assert all(after[h] == pytest.approx(before[h]) for h in kept)


def test_removed_note_loses_its_chunks_on_sync(vault_settings, db):
    path = "Evergreen/Photosynthesis.md"
    sync(vault_settings)
    embed(vault_settings)
    assert chunks(db, path)
    (vault_settings.vault.path / path).unlink()
    sync(vault_settings)
    assert chunks(db, path) == []
    assert db.execute_query("MATCH (c:Chunk) WHERE NOT (c)-[:PART_OF]->() RETURN count(c) AS n").records[0]["n"] == 0


def test_orphan_chunks_are_swept(vault_settings, db):
    sync(vault_settings)
    embed(vault_settings)
    db.execute_query("CREATE (:Chunk {uid: 'stray:0'})")
    assert embed(vault_settings).chunks["orphans swept"] == 1


def test_chunks_carry_accent_free_text_and_old_chunks_get_it_on_the_next_embed(vault_settings, db):
    sync(vault_settings)
    embed(vault_settings)
    rows = db.execute_query("MATCH (c:Chunk) RETURN c.text AS text, c.text_plain AS plain").records
    assert rows and all(r["plain"] == plain(r["text"]) for r in rows)
    # Chunks from before text_plain existed: filled in, without embedding them again.
    db.execute_query("MATCH (c:Chunk) REMOVE c.text_plain")
    report = embed(vault_settings)
    assert report.chunks["search text filled"] == len(rows) and report.chunks["newly embedded"] == 0
    assert embed(vault_settings).chunks["search text filled"] == 0


def test_dimension_change_stops_until_rebuild(vault_settings, db):
    sync(vault_settings)
    embed(vault_settings)
    with pytest.raises(ModelMismatch, match="32 dimensions"):
        embed(vault_settings, fake_embedder(48))
    report = embed(vault_settings, fake_embedder(48), rebuild=True)
    assert report.chunks["dropped by rebuild"] > 0
    with GraphClient(vault_settings.neo4j) as g:
        assert store.index_dimensions(g) == 48
    assert {len(c["v"]) for c in chunks(db)} == {48}


def test_model_change_stops_embed_and_search(vault_settings, db):
    sync(vault_settings)
    embed(vault_settings)
    other = fake_embedder(DIMS, model_id="fake:other")
    with pytest.raises(ModelMismatch, match="fake:bow"):
        embed(vault_settings, other)
    with GraphClient(vault_settings.neo4j) as g, pytest.raises(ModelMismatch):
        search_chunks(g, other, "anything")


def test_dry_run_writes_nothing(vault_settings, db):
    sync(vault_settings)
    e = fake_embedder(DIMS)
    report = embed(vault_settings, e, dry_run=True)
    assert report.chunks["to embed"] > 0
    assert e.backend.calls == []
    assert chunks(db) == []


def test_search_finds_the_note_whose_chunk_it_repeats(vault_settings, db, records):
    with GraphClient(vault_settings.neo4j) as g:
        sync(vault_settings)
        with pytest.raises(NoIndex):
            search_chunks(g, fake_embedder(DIMS), "x")
        embed(vault_settings)
        target = expected_chunks(vault_settings, records)["Evergreen/Photosynthesis.md"][0]
        hits = search_chunks(g, fake_embedder(DIMS), target.embed_text, limit=3)
    assert hits[0].path == "Evergreen/Photosynthesis.md"
    assert len({h.path for h in hits}) == len(hits) <= 3


def test_block_chunks_are_blocks_and_other_chunks_are_not(vault_settings, db, records):
    sync(vault_settings)
    embed(vault_settings)
    rows = [r.data() for r in db.execute_query(
        "MATCH (c:Chunk)-[:PART_OF]->(n:Note) RETURN n.path AS path, [l IN labels(n) WHERE l <> 'Note'][0] AS label, "
        "c.section AS section, c:Block AS is_block, c.block AS block, c.text_tokens AS text_tokens, c.link_keys AS link_keys"
    ).records]
    blocks = [r for r in rows if r["is_block"]]
    assert blocks and {(r["label"], r["section"]) for r in blocks} == {("Literature", "Content")}
    assert all(r["block"] is not None and r["text_tokens"] is not None and r["link_keys"] is not None for r in blocks)
    others = [r for r in rows if not r["is_block"]]
    assert others and all(r["block"] is None and r["text_tokens"] is None and r["link_keys"] is None for r in others)
    assert {r["section"] for r in others if r["label"] == "Literature"} >= {"Summary"}
    # Blocks stay in the vector index.
    hits = db.execute_query(
        "MATCH (c:Block) WITH c LIMIT 1 CALL db.index.vector.queryNodes('chunk_embedding', 5, c.embedding) "
        "YIELD node RETURN count(node) AS n").records
    assert hits[0]["n"] == 5


def test_changed_chunking_settings_chunk_every_note_again_on_the_next_embed(vault_settings, db):
    sync(vault_settings)
    old = vault_settings.model_copy(update={"chunking": vault_settings.chunking.model_copy(update={"split_by_block": []})})
    embed(old)
    assert db.execute_query("MATCH (c:Block) RETURN count(c) AS n").records[0]["n"] == 0
    e = fake_embedder(DIMS)
    report = embed(vault_settings, e)
    assert report.notes["chunked again: chunking settings changed"] == report.notes["changed"] > 0
    assert db.execute_query("MATCH (c:Block) RETURN count(c) AS n").records[0]["n"] > 0
    # Only the new block texts were embedded; every other chunk kept its vector.
    reached = chunks(db)
    db.execute_query("MATCH (n) DETACH DELETE n")
    sync(vault_settings)
    embed(vault_settings)
    assert [(c["uid"], c["h"]) for c in chunks(db)] == [(c["uid"], c["h"]) for c in reached]
    assert len(e.backend.calls) and report.chunks["reused vectors"] > 0
    assert embed(vault_settings).notes["changed"] == 0
