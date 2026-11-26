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
    """Apply the constraints and indexes in schema/schema.cypher."""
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
