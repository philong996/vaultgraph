"""Chunk storage in Neo4j: state, reuse, batched writes, sweep, the model check,
and rebuild. All Cypher goes through `GraphClient` named queries (principle 3).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from neo4j import ManagedTransaction

from vaultgraph.embed.embedder import EmbedError
from vaultgraph.graph.client import GraphClient, load_query
from vaultgraph.models.lexical import Chunk
from vaultgraph.text import plain

INDEX = "chunk_embedding"


class ModelMismatch(EmbedError):
    """The stored vectors were made by another model or with another dimension."""


class WriteError(EmbedError):
    """A write wrote fewer rows than expected; the transaction was rolled back."""


@dataclass
class NoteState:
    path: str
    body_hash: str | None
    chunked_hash: str | None
    chunked_with: str | None = None


@dataclass
class NoteChunks:
    """One note's new chunks, each with its vector, ready to write."""

    path: str
    body_hash: str
    chunks: list[Chunk]
    vectors: list[list[float]]


def note_state(client: GraphClient) -> list[NoteState]:
    return [NoteState(**r) for r in client.run_named("embed/note_state")]


def stored_vectors(client: GraphClient, paths: list[str]) -> dict[str, dict[str, list[float]]]:
    """path -> text_hash -> vector."""
    out: dict[str, dict[str, list[float]]] = defaultdict(dict)
    if paths:
        for r in client.run_named("embed/chunks_for_notes", paths=paths):
            if r["embedding"] is not None:
                out[r["path"]][r["text_hash"]] = list(r["embedding"])
    return out


def reuse(chunks: list[Chunk], stored: dict[str, list[float]]) -> list[list[float] | None]:
    """The stored vector of each chunk whose text_hash is unchanged, whatever its order; None: embed it."""
    return [stored.get(c.text_hash) for c in chunks]


def index_dimensions(client: GraphClient) -> int | None:
    rows = client.run_named("embed/index_info")
    return int(rows[0]["dimensions"]) if rows else None


def chunk_models(client: GraphClient) -> dict[str, int]:
    return {r["model"]: r["chunks"] for r in client.run_named("embed/chunk_models")}


def check_model(client: GraphClient, model_id: str, dimensions: int) -> None:
    """Stop if the stored index or chunks come from another model or dimension."""
    problems = []
    dims = index_dimensions(client)
    if dims is not None and dims != dimensions:
        problems.append(f"the {INDEX} index has {dims} dimensions, embedding.dimensions is {dimensions}")
    others = {m: n for m, n in chunk_models(client).items() if m != model_id}
    for m, n in sorted(others.items(), key=lambda kv: str(kv[0])):
        problems.append(f"{n} chunks were embedded with {m}, the configured model is {model_id}")
    if problems:
        raise ModelMismatch(
            "; ".join(problems) + ". Vectors from different models can't share an index: "
            "run `vaultgraph embed --rebuild` to embed everything again."
        )


def ensure_index(client: GraphClient, dimensions: int) -> None:
    if not isinstance(dimensions, int) or isinstance(dimensions, bool) or dimensions <= 0:
        raise ValueError(f"dimensions must be a positive int: {dimensions!r}")
    client.run_cypher(load_query("embed/create_vector_index").replace("{dimensions}", str(dimensions)))
    # Wait for the index to be online, so a search right after embed sees it.
    client.run_cypher("CALL db.awaitIndexes(300)")


def rebuild(client: GraphClient) -> int:
    """Drop the vector index and every chunk, and mark every note as not chunked."""
    client.run_cypher(load_query("embed/drop_vector_index"))
    deleted = client.run_named("embed/delete_all_chunks")[0]["n"]
    client.run_named("embed/clear_chunked_hash")
    return deleted


def write(
    client: GraphClient, notes: list[NoteChunks], model_id: str, embedded_at: datetime, chunked_with: str
) -> tuple[int, int]:
    """Replace the chunks of `notes` in one transaction, and mark them chunked at their
    body_hash with these chunking settings (`chunked_with`). Returns (deleted, created)."""
    rows = [
        {**c.model_dump(include={"uid", "path", "section", "heading_path", "order", "text", "text_hash", "tokens",
                                 "block", "text_tokens", "link_keys"}),
         "text_plain": plain(c.text), "embedding": v}
        for n in notes for c, v in zip(n.chunks, n.vectors, strict=True)
    ]
    paths = [n.path for n in notes]

    def work(tx: ManagedTransaction) -> tuple[int, int]:
        deleted = tx.run(load_query("embed/delete_chunks"), paths=paths).single()["n"]
        created = 0
        if rows:
            created = tx.run(
                load_query("embed/create_chunks"), rows=rows, model=model_id, embedded_at=embedded_at
            ).single()["n"]
        if created != len(rows):
            raise WriteError(f"wrote {created} of {len(rows)} chunks: a note is missing from Neo4j (run `vaultgraph sync`)")
        marked = tx.run(
            load_query("embed/set_chunked_hash"),
            rows=[{"path": n.path, "body_hash": n.body_hash} for n in notes],
            chunked_with=chunked_with,
        ).single()["n"]
        if marked != len(notes):
            raise WriteError(f"marked {marked} of {len(notes)} notes: a note is missing from Neo4j (run `vaultgraph sync`)")
        return deleted, created

    return client.write(work)


def fill_plain(client: GraphClient) -> int:
    """Set text_plain on chunks written before it existed, without re-embedding them."""
    rows = [{"uid": r["uid"], "text_plain": plain(r["text"])} for r in client.run_named("embed/chunks_without_plain")]
    if not rows:
        return 0
    return client.run_named("embed/set_text_plain", rows=rows)[0]["n"]


def sweep(client: GraphClient) -> int:
    return client.run_named("embed/sweep_orphans")[0]["n"]


def chunk_count(client: GraphClient) -> int:
    return client.run_named("embed/chunk_count")[0]["n"]
