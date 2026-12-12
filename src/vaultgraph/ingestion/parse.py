"""scan -> detect changes -> parse -> resolve. Loading into Neo4j is done by
`ingestion.sync`, so this module needs no Neo4j.

Writes `output/notes.jsonl` as a debug artifact, the full report to
`output/sync-run.md` (with the time each step took), and returns the report.
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from vaultgraph.config import Settings
from vaultgraph.models.domain import NoteEntry, ParsedNote, StoredNote
from vaultgraph.ingestion import changes
from vaultgraph.ingestion.resolver import ResolveStats, TitleIndex, resolve_record
from vaultgraph.ingestion.parser import parse_note
from vaultgraph.ingestion.scanner import VaultFile, scan


@dataclass
class SyncReport:
    status: Counter = field(default_factory=Counter)
    rebuilt: int = 0
    affected: int = 0
    links: ResolveStats = field(default_factory=ResolveStats)
    unknown_fields: Counter = field(default_factory=Counter)
    unknown_frontmatter: Counter = field(default_factory=Counter)  # "Entity.field" -> notes
    duplicate_titles: dict[str, list[str]] = field(default_factory=dict)
    parse_errors: dict[str, list[str]] = field(default_factory=dict)
    files: Counter = field(default_factory=Counter)  # scanner kinds
    timings: dict[str, float] = field(default_factory=dict)  # step -> seconds, in run order
    neo4j: list[str] = field(default_factory=list)  # what the load did, set by ingestion.sync
    vault: Path | None = None
    output: Path | None = None
    report_file: Path | None = None

    @contextmanager
    def timed(self, step: str) -> Iterator[None]:
        """Add the time spent in the block to `step` (repeated blocks add up)."""
        start = time.perf_counter()
        try:
            yield
        finally:
            self.timings[step] = self.timings.get(step, 0.0) + time.perf_counter() - start

    def lines(self, max_items: int | None = 10) -> list[str]:
        """The report as readable blocks: one count per line, long lists cut to
        `max_items` (None: nothing is cut)."""
        out: list[str] = []
        statuses = Counter({k: self.status.get(k, 0) for k in ("new", "modified", "unchanged", "removed")})
        _block(out, "Files", Counter(dict(sorted(self.files.items()))), keep_order=True)
        _block(out, "Notes", statuses, keep_order=True)
        out.append(f"  rebuild    {self.rebuilt}  ({self.affected} only because their links changed)")
        _block(out, "Links", Counter(dict(sorted(self.links.counts.items()))), keep_order=True)
        _block(out, "Dropped link targets (file: links)", self.links.dropped_targets, max_items)
        _block(out, "Unknown inline keys", self.unknown_fields, max_items)
        _block(out, "Unknown frontmatter (entity.field: notes)", self.unknown_frontmatter, max_items)
        if self.duplicate_titles:
            out += ["", f"Duplicate titles ({len(self.duplicate_titles)})"]
            items = list(self.duplicate_titles.values())
            for paths in items[:max_items]:
                out.append("  " + "  |  ".join(paths))
            _more(out, len(items), len(items[:max_items]))
        if self.parse_errors:
            out += ["", f"Parse errors ({len(self.parse_errors)} notes)"]
            items = sorted(self.parse_errors.items())
            for path, errors in items[:max_items]:
                out.append(f"  {path}")
                out += [f"      {e}" for e in errors]
            _more(out, len(items), len(items[:max_items]))
        if self.neo4j:
            out += ["", "Neo4j"]
            out += [f"  {line}" for line in self.neo4j]
        if self.timings:
            rows = {**self.timings, "total": sum(self.timings.values())}
            width = max(len(k) for k in rows)
            out += ["", "Time (seconds)"]
            out += [f"  {k:<{width}}  {v:7.3f}" for k, v in rows.items()]
        if self.output:
            out += ["", f"Wrote {self.output}"]
        if self.report_file:
            out.append(f"Wrote {self.report_file} (full report)")
        return out


    def markdown(self) -> str:
        """The full report as Markdown: the same blocks as `lines()`, nothing cut."""
        statuses = {k: self.status.get(k, 0) for k in ("new", "modified", "unchanged", "removed")}
        out = ["# Sync run", "", f"Vault: `{self.vault}`"]
        _md_table(out, "Files", ("Kind", "Files"), sorted(self.files.items()))
        _md_table(out, "Notes", ("Status", "Notes"), list(statuses.items()))
        out += ["", f"Rebuilt: {self.rebuilt} ({self.affected} only because their links changed)."]
        _md_table(out, "Links", ("Resolution", "Links"), sorted(self.links.counts.items()))
        _md_table(out, "Dropped link targets", ("File", "Links"), self.links.dropped_targets.most_common())
        _md_table(out, "Unknown inline keys", ("Key", "Notes"), self.unknown_fields.most_common())
        _md_table(out, "Unknown frontmatter", ("Entity.field", "Notes"), self.unknown_frontmatter.most_common())
        if self.duplicate_titles:
            out += ["", f"## Duplicate titles ({len(self.duplicate_titles)})", ""]
            out += ["- " + ", ".join(f"`{p}`" for p in paths) for paths in self.duplicate_titles.values()]
        if self.parse_errors:
            out += ["", f"## Parse errors ({len(self.parse_errors)} notes)", ""]
            for path, errors in sorted(self.parse_errors.items()):
                out.append(f"- `{path}`")
                out += [f"  - {_md(e)}" for e in errors]
        if self.neo4j:
            out += ["", "## Neo4j", ""]
            out += [f"- {_md(' '.join(line.split()))}" for line in self.neo4j]
        if self.timings:
            rows = [*self.timings.items(), ("**total**", sum(self.timings.values()))]
            _md_table(out, "Time", ("Step", "Seconds"), [(k, f"{v:.3f}") for k, v in rows], align_right=True)
        if self.output:
            out += ["", "## Output", "", f"- `{self.output}`"]
            if self.report_file:
                out.append(f"- `{self.report_file}`")
        return "\n".join(out) + "\n"

    def write(self) -> None:
        """(Re)write the full report next to notes.jsonl."""
        if self.report_file:
            self.report_file.write_text(self.markdown(), encoding="utf-8")


def _md(text: object) -> str:
    """Escape table pipes, and `<`/`>` so text like `<subtype>` isn't read as HTML."""
    return str(text).replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def _md_table(out: list[str], title: str, header: tuple[str, str], rows: list, align_right: bool = False) -> None:
    """A `## title` and a two-column table; nothing when there are no rows."""
    if not rows:
        return
    out += ["", f"## {title}", "", f"| {header[0]} | {header[1]} |", f"| --- | {'---:' if align_right else '---'} |"]
    out += [f"| {_md(k)} | {_md(v)} |" for k, v in rows]


def _block(out: list[str], title: str, counts: Counter, max_items: int | None = None, keep_order: bool = False) -> None:
    """A titled block of `name  count` lines, names padded to one column."""
    if not counts:
        return
    items = list(counts.items()) if keep_order else counts.most_common()
    shown = items[:max_items] if max_items else items
    width = max(len(str(k)) for k, _ in shown)
    out += ["", title]
    out += [f"  {str(k):<{width}}  {v}" for k, v in shown]
    _more(out, len(items), len(shown))


def _more(out: list[str], total: int, shown: int) -> None:
    if total > shown:
        out.append(f"  … and {total - shown} more (see sync-run.md)")


def parse_file(f: VaultFile, settings: Settings) -> ParsedNote:
    text = f.abs_path.read_text(encoding="utf-8", errors="replace")
    return parse_note(f.path, text, settings.parser, settings.relations, mtime=f.mtime)


def run(
    settings: Settings,
    stored: dict[str, StoredNote],
    full: bool = False,
    output: Path | None = None,
    timings: dict[str, float] | None = None,
) -> tuple[list[NoteEntry], SyncReport]:
    """`timings` holds steps the caller already ran (e.g. reading Neo4j); they
    come first in the report's time block."""
    vault = settings.vault
    if not vault.path.is_dir():
        raise FileNotFoundError(f"vault not found: {vault.path}")
    report = SyncReport(timings=dict(timings or {}), vault=vault.path)
    with report.timed("scan vault"):
        files = scan(vault.path, vault.include_folders, vault.exclude)
    notes = [f for f in files if f.is_note]
    by_path = {f.path: f for f in notes}
    with report.timed("build title index"):
        index = TitleIndex.build(files)

    report.files = Counter(f.kind for f in files)
    report.duplicate_titles = index.duplicate_titles()

    with report.timed("detect changes"):
        p = changes.plan(notes, stored, full=full)
    report.affected = len(p.affected)

    entries: list[NoteEntry] = []
    report.timings.setdefault("parse notes", 0.0)
    report.timings.setdefault("resolve links", 0.0)
    for path in p.to_parse:
        with report.timed("parse notes"):
            rec = parse_file(by_path[path], settings)
        with report.timed("resolve links"):
            report.links.merge(resolve_record(rec, index))
        status = changes.classify(path, rec.node.body_hash, p, stored)
        rebuild = full or status != "unchanged" or path in p.affected
        entries.append(NoteEntry(status=status, rebuild=rebuild, path=path, mtime=rec.node.mtime, body_hash=rec.node.body_hash, note=rec))
        if rec.parse_errors:
            report.parse_errors[path] = rec.parse_errors
        report.unknown_fields.update(rec.unknown_fields)
        report.unknown_frontmatter.update(f"{rec.node.label}.{k}" for k in rec.unknown_frontmatter)

    for path in p.skipped:
        s = stored[path]
        entries.append(NoteEntry(status="unchanged", path=path, mtime=s.mtime, body_hash=s.body_hash))
    for path in p.removed:
        s = stored[path]
        entries.append(NoteEntry(status="removed", rebuild=False, path=path, mtime=s.mtime, body_hash=s.body_hash))

    entries.sort(key=lambda e: e.path)
    report.status = Counter(e.status for e in entries)
    report.rebuilt = sum(e.rebuild for e in entries)

    out = output or settings.output_dir / "notes.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with report.timed("write notes.jsonl"), out.open("w", encoding="utf-8") as fh:
        for e in entries:
            fh.write(e.to_json_line() + "\n")
    report.output = out
    report.report_file = out.parent / "sync-run.md"
    report.write()
    return entries, report
