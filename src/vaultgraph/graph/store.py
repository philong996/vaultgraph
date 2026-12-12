"""The stored chunks and their vector index, as the read path and `embed` both see them:
the index's dimensions, the chunk count, and the check that the stored vectors come
from the configured model. Writes are in `ingestion.chunks`.
"""

from __future__ import annotations

from vaultgraph.embedding.embedder import EmbedError
from vaultgraph.graph.client import GraphClient

INDEX = "chunk_embedding"


class ModelMismatch(EmbedError):
    """The stored vectors were made by another model or with another dimension."""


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


def chunk_count(client: GraphClient) -> int:
    return client.run_named("embed/chunk_count")[0]["n"]
