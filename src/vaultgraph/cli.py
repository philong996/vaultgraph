"""`vaultgraph` command-line entry point."""

from __future__ import annotations

import json
import os
import time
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
def sync(
    full: bool = typer.Option(False, "--full", help="Ignore mtime, re-parse every note, and rebuild its edges"),
    offline: bool = typer.Option(False, "--offline", help="Don't read Neo4j; treat every note as new"),
) -> None:
    """Run the sync pipeline (Phase 1: scan, detect changes, parse, resolve, write notes.jsonl)."""
    from vaultgraph.sync import pipeline

    s = _load_settings()
    stored = {}
    timings: dict[str, float] = {}
    if not offline:
        from neo4j.exceptions import AuthError, ServiceUnavailable

        from vaultgraph.graph.client import GraphClient

        try:
            start = time.perf_counter()
            with GraphClient(s.neo4j) as g:
                stored = g.fetch_note_state()
            timings["read Neo4j state"] = time.perf_counter() - start
        except (ServiceUnavailable, AuthError, ValueError) as e:
            typer.echo(f"Neo4j unavailable at {s.neo4j.uri} ({type(e).__name__}).", err=True)
            typer.echo("Start it with `docker compose up -d`, or pass --offline.", err=True)
            raise typer.Exit(1)
    _, report = pipeline.run(s, stored, full=full, timings=timings)
    typer.echo(f"Vault {s.vault.path}")
    for line in report.lines():
        typer.echo(line)


if __name__ == "__main__":
    app()
