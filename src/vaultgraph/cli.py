"""`vaultgraph` command-line entry point."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import typer

from vaultgraph.config import Settings, VaultPathNotSet, load_settings

app = typer.Typer(no_args_is_help=True, add_completion=False)


def _load_settings(path: Path | None = None) -> Settings:
    try:
        return load_settings(path)
    except VaultPathNotSet as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)


@app.callback()
def main(
    vault: Path | None = typer.Option(
        None, "--vault", help="Vault folder; overrides VAULTGRAPH_VAULT_PATH in .env", envvar="VAULTGRAPH_VAULT_PATH"
    ),
) -> None:
    """GraphRAG over an Obsidian vault."""
    if vault is not None:
        # load_settings() reads this override in every command.
        os.environ["VAULTGRAPH_VAULT_PATH"] = str(vault.expanduser().resolve())


@app.command()
def config(path: Path | None = typer.Option(None, "--config", help="config.yaml to load")) -> None:
    """Print the effective settings (secrets masked)."""
    s = _load_settings(path)
    data = s.model_dump(mode="json")
    if data["neo4j"]["password"]:
        data["neo4j"]["password"] = "***"
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False))


@app.command()
def parse(
    file: Path = typer.Argument(..., help="A note, absolute or relative to the vault"),
    resolve: bool = typer.Option(True, help="Resolve links against the vault file list"),
) -> None:
    """Print the ParsedNote for one note, for debugging the parser."""
    from vaultgraph.sync.pipeline import parse_file
    from vaultgraph.sync.resolver import TitleIndex, resolve_record
    from vaultgraph.text import nfc
    from vaultgraph.vault.scanner import VaultFile, classify, scan

    s = _load_settings()
    vault = s.vault.path
    abs_path = file if file.is_absolute() else (vault / file)
    if not abs_path.exists():
        abs_path = file.resolve()
    if not abs_path.exists():
        raise typer.BadParameter(f"not found: {file}")
    try:
        rel = nfc(abs_path.resolve().relative_to(vault.resolve()).as_posix())
    except ValueError:
        rel = nfc(abs_path.name)
    vf = VaultFile(
        rel, abs_path, classify(rel, s.vault.include_folders, s.vault.exclude),
        datetime.fromtimestamp(abs_path.stat().st_mtime, tz=timezone.utc),
    )
    if vf.kind != "note":
        typer.echo(f"note: {rel} is {vf.kind}; parsing anyway", err=True)
    rec = parse_file(vf, s)
    if resolve and vault.is_dir():
        resolve_record(rec, TitleIndex.build(scan(vault, s.vault.include_folders, s.vault.exclude)))
    typer.echo(rec.model_dump_json(indent=2))


@app.command()
def schema() -> None:
    """Apply the constraints and indexes in queries/schema.cypher."""
    from vaultgraph.graph import schema as graph_schema
    from vaultgraph.graph.client import GraphClient

    s = _load_settings()
    with _neo4j(s), GraphClient(s.neo4j) as g:
        n = graph_schema.apply(g)
    typer.echo(f"Applied {n} schema statements to {s.neo4j.uri}")


@app.command()
def sync(
    full: bool = typer.Option(False, "--full", help="Ignore mtime, re-parse every note, and rebuild its edges"),
    offline: bool = typer.Option(False, "--offline", help="Don't use Neo4j; treat every note as new"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Read Neo4j and write output/, but don't write to Neo4j"),
    allow_deletes: bool = typer.Option(False, "--allow-deletes", help="Skip the guard against deleting many notes"),
) -> None:
    """Sync the vault into Neo4j: scan, detect changes, parse, resolve, load."""
    from vaultgraph.sync import runner

    s = _load_settings()
    stopped: runner.DeleteGuardStop | None = None
    with _neo4j(s):
        try:
            result = runner.run(s, full=full, offline=offline, dry_run=dry_run, allow_deletes=allow_deletes)
        except runner.DeleteGuardStop as e:
            stopped = e
    if stopped:
        typer.echo(f"Delete guard: {stopped}.", err=True)
        typer.echo("Nothing was written. Check the vault path, or pass --allow-deletes.", err=True)
        raise typer.Exit(1)
    typer.echo(f"Vault {s.vault.path}")
    for line in result.report.lines():
        typer.echo(line)


@app.command("graph-health")
def graph_health() -> None:
    """Write output/graph-health.md: graph counts, checks, and duplicate titles."""
    from vaultgraph.graph.client import GraphClient
    from vaultgraph.reports import graph_health as health_report

    s = _load_settings()
    with _neo4j(s), GraphClient(s.neo4j) as g:
        result = health_report.collect(g, s)
    path = health_report.write(result, s.output_dir / "graph-health.md")
    typer.echo(f"Wrote {path}")
    for title, rows in result.failed_checks.items():
        typer.echo(f"Check failed: {title} ({rows} rows)", err=True)
    if result.failed_checks:
        raise typer.Exit(1)


@app.command()
def knowledge() -> None:
    """Write output/knowledge.md: the Phase 3 knowledge features."""
    from vaultgraph.graph.client import GraphClient
    from vaultgraph.reports import knowledge as knowledge_report

    s = _load_settings()
    with _neo4j(s), GraphClient(s.neo4j) as g:
        result = knowledge_report.collect(g, s)
    path = knowledge_report.write(result, s.output_dir / "knowledge.md")
    typer.echo(f"Wrote {path}")


@app.command()
def embed(
    full: bool = typer.Option(False, "--full", help="Chunk every note again; unchanged chunk text keeps its vector"),
    rebuild: bool = typer.Option(False, "--rebuild", help="Drop the vector index and all chunks, then embed everything"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Report what would be embedded; no model loaded, nothing written"),
) -> None:
    """Chunk and embed new or changed notes into Neo4j. Run `sync` first."""
    from vaultgraph.embed import runner

    s = _load_settings()
    with _neo4j(s), _embed_errors():
        embedder, counter = _embedder(s)
        result = runner.run(
            s, embedder, counter,
            full=full, rebuild=rebuild, dry_run=dry_run, progress=_progress,
        )
    typer.echo(f"{result.summary()}; wrote {result.report_file}")


@app.command()
def pipeline(
    full: bool = typer.Option(False, "--full", help="Sync with --full: re-parse every note and rebuild its edges"),
    allow_deletes: bool = typer.Option(False, "--allow-deletes", help="Skip the guard against deleting many notes"),
) -> None:
    """Run the full flow: sync the vault into Neo4j, then embed the changed notes."""
    from vaultgraph import flow
    from vaultgraph.sync import runner as sync_runner

    s = _load_settings()
    with _neo4j(s):
        try:
            result = flow.run(s, lambda: _embedder(s), full=full, allow_deletes=allow_deletes, progress=_progress)
        except sync_runner.DeleteGuardStop as e:
            typer.echo(f"Delete guard: {e}.", err=True)
            typer.echo("Nothing was written or embedded. Check the vault path, or pass --allow-deletes.", err=True)
            raise typer.Exit(1)
    typer.echo(f"Vault {s.vault.path}")
    for line in result.sync.report.lines():
        typer.echo(line)
    typer.echo("")
    if result.embed:
        typer.echo(f"{result.embed.summary()}; wrote {result.embed.report_file}")
    else:
        typer.echo(f"Embed failed: {result.embed_error}", err=True)
        typer.echo("The graph is synced; run `vaultgraph embed` once the problem is fixed.", err=True)
    typer.echo(f"Wrote {result.report_file}")
    if not result.ok:
        raise typer.Exit(1)


@app.command()
def search(
    query: str = typer.Argument(..., help="What to look for, in any language"),
    limit: int = typer.Option(10, "--limit", min=1, help="Notes to show"),
) -> None:
    """Find the notes whose chunks are nearest to QUERY."""
    from vaultgraph.embed.search import search_chunks
    from vaultgraph.graph.client import GraphClient
    from vaultgraph.reports.markdown import name

    s = _load_settings()
    with _neo4j(s), _embed_errors(), GraphClient(s.neo4j) as g:
        embedder, _ = _embedder(s)
        hits = search_chunks(g, embedder, query, limit)
    if not hits:
        typer.echo("No results.")
    for h in hits:
        snippet = " ".join(h.text.split())
        snippet = snippet if len(snippet) <= 100 else snippet[:99] + "…"
        where = f" > {h.heading_path}" if h.heading_path else ""
        typer.echo(f"{h.score:.3f}  {name(h.path)}{where}")
        typer.echo(f"       {snippet}")


@app.command()
def serve(
    port: int | None = typer.Option(None, "--port", help="Port on 127.0.0.1; default api.port in config.yaml"),
    reload: bool = typer.Option(False, "--reload", help="Restart when the code changes, for backend development"),
) -> None:
    """Run the backend API for the web app on 127.0.0.1. The web app runs on its own port (web/)."""
    import uvicorn

    s = _load_settings()
    port = port or s.api.port
    web = s.api.cors_origins[0] if s.api.cors_origins else None
    typer.echo(f"API on http://127.0.0.1:{port}/api (docs: http://127.0.0.1:{port}/docs)")
    if web:
        typer.echo(f"Web app: {web}  (run `make serve-web` in another terminal)")
    if port != s.api.port:
        os.environ["VAULTGRAPH_API_PORT"] = str(port)
    uvicorn.run(
        "vaultgraph.api.server:app", factory=True, host="127.0.0.1", port=port, reload=reload,
        reload_dirs=[str(Path(__file__).parent)] if reload else None,
    )


def _embedder(s: Settings):
    from vaultgraph.embed.backends import make_embedder
    from vaultgraph.embed.tokens import TokenCounter

    return make_embedder(s), TokenCounter(s.chunking.tokenizer)


def _progress(done: int, total: int) -> None:
    typer.echo(f"\rEmbedding chunks {done}/{total}", nl=done >= total, err=True)


@contextmanager
def _embed_errors():
    """Embedding errors and a missing `embed` extra become a message and exit code 1."""
    from vaultgraph.embed.embedder import EmbedError

    try:
        yield
    except EmbedError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)
    except ImportError as e:
        typer.echo(f"{e.name} is not installed: run `uv sync --extra embed`.", err=True)
        raise typer.Exit(1)


@contextmanager
def _neo4j(s: Settings):
    """Turn a connection failure into a short message and exit code 1."""
    from neo4j.exceptions import AuthError, ServiceUnavailable

    try:
        yield
    except (ServiceUnavailable, AuthError) as e:
        typer.echo(f"Neo4j unavailable at {s.neo4j.uri} ({type(e).__name__}).", err=True)
        typer.echo("Start it with `make up` (docker compose up -d), or pass --offline to sync.", err=True)
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
