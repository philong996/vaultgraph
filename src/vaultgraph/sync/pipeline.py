"""scan -> detect changes -> parse -> resolve -> (load, Phase 2).

Writes `output/notes.jsonl` as a debug artifact and returns a report.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from vaultgraph.config import Settings
from vaultgraph.models import NoteEntry, NoteRecord, StoredNote
from vaultgraph.sync import changes
from vaultgraph.sync.resolver import ResolveStats, TitleIndex, resolve_record
from vaultgraph.vault.parser import parse_note
from vaultgraph.vault.scanner import VaultFile, scan


@dataclass
class SyncReport:
    status: Counter = field(default_factory=Counter)
    rebuilt: int = 0
    affected: int = 0
    links: ResolveStats = field(default_factory=ResolveStats)
    unknown_fields: Counter = field(default_factory=Counter)
    duplicate_titles: dict[str, list[str]] = field(default_factory=dict)
    parse_errors: dict[str, list[str]] = field(default_factory=dict)
    files: Counter = field(default_factory=Counter)  # scanner kinds
    output: Path | None = None

    def lines(self) -> list[str]:
        out = [
            "files:    " + ", ".join(f"{k}={v}" for k, v in sorted(self.files.items())),
            "notes:    " + ", ".join(f"{k}={self.status.get(k, 0)}" for k in ("new", "modified", "unchanged", "removed")),
            f"rebuild:  {self.rebuilt} notes ({self.affected} only because their links changed)",
            "links:    " + ", ".join(f"{k}={v}" for k, v in sorted(self.links.counts.items())),
        ]
        if self.unknown_fields:
            out.append("unknown inline keys: " + ", ".join(f"{k}={v}" for k, v in self.unknown_fields.most_common()))
        if self.duplicate_titles:
            out.append(f"duplicate titles: {len(self.duplicate_titles)}")
            out += [f"  {', '.join(paths)}" for paths in self.duplicate_titles.values()]
        if self.parse_errors:
            out.append(f"parse errors: {len(self.parse_errors)} notes")
            out += [f"  {p}: {'; '.join(e)}" for p, e in sorted(self.parse_errors.items())]
        if self.output:
            out.append(f"wrote {self.output}")
        return out


def parse_file(f: VaultFile, settings: Settings) -> NoteRecord:
    text = f.abs_path.read_text(encoding="utf-8", errors="replace")
    return parse_note(f.path, text, settings.parser, settings.relations, mtime=f.mtime)


def run(
    settings: Settings,
    stored: dict[str, StoredNote],
    full: bool = False,
    output: Path | None = None,
) -> tuple[list[NoteEntry], SyncReport]:
    vault = settings.vault
    if not vault.path.is_dir():
        raise FileNotFoundError(f"vault not found: {vault.path}")
    files = scan(vault.path, vault.include_folders, vault.exclude)
    notes = [f for f in files if f.is_note]
    by_path = {f.path: f for f in notes}
    index = TitleIndex.build(files)

    report = SyncReport(files=Counter(f.kind for f in files))
    report.duplicate_titles = index.duplicate_titles()

    p = changes.plan(notes, stored, full=full)
    report.affected = len(p.affected)

    entries: list[NoteEntry] = []
    records: list[NoteRecord] = []
    for path in p.to_parse:
        rec = parse_file(by_path[path], settings)
        report.links.merge(resolve_record(rec, index))
        status = changes.classify(path, rec.body_hash, p, stored)
        rebuild = status != "unchanged" or path in p.affected
        records.append(rec)
        entries.append(NoteEntry(status=status, rebuild=rebuild, path=path, mtime=rec.mtime, body_hash=rec.body_hash, note=rec))
        if rec.parse_errors:
            report.parse_errors[path] = rec.parse_errors
        report.unknown_fields.update(rec.unknown_fields)

    _mark_chapters(records)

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
    with out.open("w", encoding="utf-8") as fh:
        for e in entries:
            fh.write(e.to_json_line() + "\n")
    report.output = out
    return entries, report


def _mark_chapters(records: list[NoteRecord]) -> None:
    """Targets of `has_chapter` get role = chapter (only among parsed notes;
    the Phase 2 loader derives it from :HAS_CHAPTER for the rest)."""
    by_path = {r.path: r for r in records}
    for r in records:
        for ch in r.chapters:
            target = by_path.get(ch.resolved_path or "")
            if ch.resolution == "note" and target and target.role is None:
                target.role = "chapter"
