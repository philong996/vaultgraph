"""One `sync`: read Neo4j state -> parse -> delete guard -> schema -> load.

Kept out of `cli` so the integration tests can run it against a test
database with explicit settings.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from vaultgraph.config import Settings
from vaultgraph.ingestion import loader, rows, schema
from vaultgraph.graph.client import GraphClient
from vaultgraph.ingestion.loader import LoadStats
from vaultgraph.models.domain import NoteEntry
from vaultgraph.ingestion import parse
from vaultgraph.ingestion.parse import SyncReport


class DeleteGuardStop(RuntimeError):
    """The sync would delete too many notes; nothing was written."""


@dataclass
class SyncResult:
    entries: list[NoteEntry]
    report: SyncReport
    load: LoadStats | None = None  # None: nothing was loaded (offline, dry run, or stopped)


def run(
    settings: Settings,
    full: bool = False,
    offline: bool = False,
    dry_run: bool = False,
    allow_deletes: bool = False,
) -> SyncResult:
    if offline:
        entries, report = parse.run(settings, {}, full=full)
        return SyncResult(entries, report)

    with GraphClient(settings.neo4j) as client:
        start = time.perf_counter()
        stored = client.fetch_note_state()
        entries, report = parse.run(
            settings, stored, full=full, timings={"read Neo4j state": time.perf_counter() - start}
        )
        removed = report.status.get("removed", 0)
        stop = too_many = loader.too_many_deletes(removed, len(stored))
        if allow_deletes:
            stop = False

        if too_many:
            verb = "allowed by --allow-deletes" if allow_deletes else "stopped"
            report.neo4j.append(f"delete guard: {removed} of {len(stored)} stored notes would be removed ({verb})")
        if dry_run:
            would = "would stop" if stop else "would load"
            report.neo4j.append(f"dry run: nothing written ({would})")
            report.write()
            return SyncResult(entries, report)
        if stop:
            report.neo4j.append("nothing written; check the vault path, or pass --allow-deletes")
            report.write()
            raise DeleteGuardStop(
                f"{removed} of {len(stored)} notes would be deleted from Neo4j for vault {settings.vault.path}"
            )

        with report.timed("apply schema"):
            schema.apply(client)
        with report.timed("build load rows"):
            plan = rows.plan(entries)
        with report.timed("load Neo4j"):
            stats = loader.load(client, plan)
        report.neo4j += [
            f"nodes deleted   {stats.deleted}",
            f"nodes upserted  {stats.upserted}",
            f"notes rebuilt   {stats.rebuilt}",
            f"edges written   {stats.edges}",
        ]
        report.write()
        return SyncResult(entries, report, stats)
