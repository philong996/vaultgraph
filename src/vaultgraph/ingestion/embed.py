"""One `vaultgraph embed` run: state -> parse -> chunk -> embed -> write -> report.

`embed` assumes `sync` ran first: it chunks the notes Neo4j holds, reading
their files with the same scanner and parser as sync.
"""

from __future__ import annotations

import statistics
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import groupby
from datetime import datetime, timezone
from pathlib import Path

from vaultgraph.config import Settings
from vaultgraph.embedding.embedder import EmbedError, Embedder
from vaultgraph.graph import store
from vaultgraph.graph.client import GraphClient
from vaultgraph.ingestion import chunker, chunks, schema
from vaultgraph.ingestion.chunks import NoteChunks
from vaultgraph.ingestion.parse import parse_file
from vaultgraph.ingestion.scanner import scan
from vaultgraph.models.domain import ParsedNote
from vaultgraph.models.lexical import Chunk

NOTES_PER_WRITE = 50  # notes per write transaction


class ChunkTooLong(EmbedError):
    """A chunk is longer than the model's input limit: a chunker bug."""


@dataclass
class EmbedReport:
    dry_run: bool = False
    rebuild: bool = False
    notes: Counter = field(default_factory=Counter)  # changed, unchanged, empty, missing from vault
    chunks: Counter = field(default_factory=Counter)
    token_counts: list[int] = field(default_factory=list)
    split_sections: int = 0
    model: dict[str, str] = field(default_factory=dict)
    timings: dict[str, float] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)  # in Neo4j, not in the vault: run sync
    report_file: Path | None = None

    @contextmanager
    def timed(self, step: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            self.timings[step] = self.timings.get(step, 0.0) + time.perf_counter() - start

    def summary(self) -> str:
        c, n = self.chunks, self.notes
        if self.dry_run:
            return (f"Dry run: would embed {c['to embed']} chunks from {n['changed']} notes "
                    f"({c['reused vectors']} reused, {sum(self.token_counts)} tokens); nothing written")
        return (f"Embedded {c['newly embedded']} chunks from {n['changed']} notes "
                f"({c['reused vectors']} reused); {c['total in Neo4j']} chunks in Neo4j")

    def markdown(self) -> str:
        out = ["# Embed run", ""]
        if self.dry_run:
            out += ["Dry run: no model loaded, nothing written.", ""]
        if self.rebuild:
            out += ["Rebuild: the vector index and every chunk were dropped first.", ""]
        out += _table("Notes", ("Notes", "Count"), list(self.notes.items()))
        out += _table("Chunks", ("Chunks", "Count"), list(self.chunks.items()))
        t = self.token_counts
        if t:
            rows = [("total", sum(t)), ("mean per chunk", round(statistics.mean(t))), ("max per chunk", max(t)),
                    ("sections split into several chunks", self.split_sections)]
            out += _table("Tokens", ("Tokens", "Value"), rows)
        out += _table("Model", ("Setting", "Value"), list(self.model.items()))
        if self.timings:
            rows = [(k, f"{v:.3f}") for k, v in self.timings.items()]
            rows.append(("**total**", f"{sum(self.timings.values()):.3f}"))
            out += _table("Time", ("Step", "Seconds"), rows, right=True)
        if self.missing:
            out += ["## In Neo4j but not in the vault", "", "Run `vaultgraph sync` first.", ""]
            out += [f"- `{p}`" for p in self.missing] + [""]
        return "\n".join(out).rstrip() + "\n"

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.markdown(), encoding="utf-8")
        self.report_file = path
        return path


def _table(title: str, header: tuple[str, str], rows: list, right: bool = False) -> list[str]:
    if not rows:
        return []
    out = [f"## {title}", "", f"| {header[0]} | {header[1]} |", f"| --- | {'---:' if right else '---'} |"]
    out += [f"| {k} | {v} |" for k, v in rows]
    return out + [""]


Progress = Callable[[int, int], None]  # (done, total) chunks embedded


def run(
    settings: Settings,
    embedder: Embedder,
    count_tokens: chunker.CountTokens,
    full: bool = False,
    rebuild: bool = False,
    dry_run: bool = False,
    progress: Progress | None = None,
    parsed: dict[str, ParsedNote] | None = None,
) -> EmbedReport:
    """`parsed`: notes already parsed in this process (by `sync`, in `vaultgraph pipeline`),
    by path. They are chunked as given; any other changed note is read from its file."""
    report = EmbedReport(dry_run=dry_run, rebuild=rebuild)
    report.model = {
        "backend": settings.embedding.backend,
        "model id": embedder.model_id,
        "dimensions": str(embedder.dimensions),
    }
    with GraphClient(settings.neo4j) as client:
        with report.timed("read state"):
            state = chunks.note_state(client)
            if not rebuild:
                store.check_model(client, embedder.model_id, embedder.dimensions)

        chunked_with = chunker.stamp(settings.chunking)
        changed = [s for s in state if full or rebuild or s.chunked_hash != s.body_hash or s.chunked_with != chunked_with]
        report.notes["changed"] = len(changed)
        restamped = sum(1 for s in changed if s.chunked_hash == s.body_hash and s.chunked_with != chunked_with)
        if restamped and not (full or rebuild):
            report.notes["chunked again: chunking settings changed"] = restamped
        report.notes["unchanged"] = len(state) - len(changed)

        with report.timed("parse and chunk"):
            notes = _chunk_notes(settings, changed, count_tokens, embedder.max_input_tokens, report, parsed or {})

        with report.timed("read stored vectors"):
            stored = {} if rebuild else chunks.stored_vectors(client, [n.path for n in notes])
        to_embed = 0
        for n in notes:
            n.vectors = chunks.reuse(n.chunks, stored.get(n.path, {}))  # type: ignore[assignment]
            to_embed += sum(v is None for v in n.vectors)
        report.chunks["chunks of changed notes"] = sum(len(n.chunks) for n in notes)
        report.chunks["block chunks of changed notes"] = sum(c.block is not None for n in notes for c in n.chunks)
        report.chunks["reused vectors"] = report.chunks["chunks of changed notes"] - to_embed
        report.chunks["to embed"] = to_embed
        report.token_counts = [c.tokens for n in notes for c in n.chunks]

        if dry_run:
            _finish(report, settings)
            return report

        if rebuild:
            with report.timed("drop chunks"):
                report.chunks["dropped by rebuild"] = chunks.rebuild(client)
        schema.apply(client)
        chunks.ensure_index(client, embedder.dimensions)

        embedded_at = datetime.now(timezone.utc)
        done = 0
        for start in range(0, len(notes), NOTES_PER_WRITE):
            batch = notes[start : start + NOTES_PER_WRITE]
            todo = [(n, i) for n in batch for i, v in enumerate(n.vectors) if v is None]
            if todo:
                with report.timed("embed"):
                    base = done
                    vectors = embedder.embed_documents(
                        [n.chunks[i].embed_text for n, i in todo],
                        progress=(lambda k: progress(base + k, to_embed)) if progress else None,
                    )
                for (n, i), v in zip(todo, vectors, strict=True):
                    n.vectors[i] = v
                done += len(todo)
            with report.timed("write"):
                deleted, created = chunks.write(client, batch, embedder.model_id, embedded_at, chunked_with)
            report.chunks["deleted"] += deleted
            report.chunks["created"] += created
        report.chunks["newly embedded"] = done
        with report.timed("write"):
            report.chunks["search text filled"] = chunks.fill_plain(client)
            report.chunks["orphans swept"] = chunks.sweep(client)
            report.chunks["total in Neo4j"] = store.chunk_count(client)
        report.model.update(getattr(embedder.backend, "details", {}))
    _finish(report, settings)
    return report


def _chunk_notes(
    settings: Settings,
    changed: list[chunks.NoteState],
    count_tokens: chunker.CountTokens,
    max_input_tokens: int,
    report: EmbedReport,
    parsed: dict[str, ParsedNote],
) -> list[NoteChunks]:
    if not changed:
        return []
    files = {}
    if any(s.path not in parsed for s in changed):  # only scan the vault when a file must be read
        vault = settings.vault
        files = {f.path: f for f in scan(vault.path, vault.include_folders, vault.exclude) if f.is_note}
    out: list[NoteChunks] = []
    for s in sorted(changed, key=lambda s: s.path):
        note = parsed.get(s.path)
        if note is None:
            f = files.get(s.path)
            if f is None:
                report.missing.append(s.path)
                continue
            note = parse_file(f, settings)
            report.notes["read from file"] += 1
        else:
            report.notes["taken from sync"] += 1
        cut = chunker.chunk(note, count_tokens, settings.chunking.max_chunk_tokens, settings.chunking.block_sections)
        for c in cut:
            if c.tokens > max_input_tokens:
                raise ChunkTooLong(
                    f"chunk {c.uid} has {c.tokens} tokens, over the model's input limit of {max_input_tokens}. "
                    "This is a chunker bug: max_chunk_tokens should keep chunks well below it."
                )
        if not cut:
            report.notes["empty (no chunks)"] += 1
        report.split_sections += _split_sections(cut)
        # chunked_hash is the parsed body_hash: if the file changed after the last sync,
        # the next sync stores this same body_hash, and the note isn't chunked again.
        out.append(NoteChunks(s.path, note.node.body_hash, cut, []))
    if report.missing:
        report.notes["missing from vault (run sync)"] = len(report.missing)
    return out


def _split_sections(chunks: list[Chunk]) -> int:
    """Sections that gave more than one chunk: runs of consecutive chunks of one section."""
    return sum(1 for _, run in groupby(chunks, key=lambda c: c.section) if len(list(run)) > 1)


def _finish(report: EmbedReport, settings: Settings) -> None:
    report.write(settings.output_dir / "embed-run.md")
