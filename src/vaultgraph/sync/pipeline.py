"""scan -> detect changes -> parse -> resolve -> (load, Phase 2).

Writes `output/notes.jsonl` as a debug artifact, the full report to
`output/report.txt`, and returns the report.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from vaultgraph.config import Settings
from vaultgraph.models.domain import LiteratureNote, NoteEntry, ParsedNote, StoredNote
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
    unknown_frontmatter: Counter = field(default_factory=Counter)  # "Entity.field" -> notes
    duplicate_titles: dict[str, list[str]] = field(default_factory=dict)
    parse_errors: dict[str, list[str]] = field(default_factory=dict)
    files: Counter = field(default_factory=Counter)  # scanner kinds
    output: Path | None = None
    report_file: Path | None = None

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
        if self.output:
            out += ["", f"Wrote {self.output}"]
        if self.report_file:
            out.append(f"Wrote {self.report_file} (full report)")
        return out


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
        out.append(f"  … and {total - shown} more (see report.txt)")


def parse_file(f: VaultFile, settings: Settings) -> ParsedNote:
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
    records: list[ParsedNote] = []
    for path in p.to_parse:
        rec = parse_file(by_path[path], settings)
        report.links.merge(resolve_record(rec, index))
        status = changes.classify(path, rec.node.body_hash, p, stored)
        rebuild = status != "unchanged" or path in p.affected
        records.append(rec)
        entries.append(NoteEntry(status=status, rebuild=rebuild, path=path, mtime=rec.node.mtime, body_hash=rec.node.body_hash, note=rec))
        if rec.parse_errors:
            report.parse_errors[path] = rec.parse_errors
        report.unknown_fields.update(rec.unknown_fields)
        report.unknown_frontmatter.update(f"{rec.node.label}.{k}" for k in rec.unknown_frontmatter)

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
    report.report_file = out.parent / "report.txt"
    report.report_file.write_text(
        "\n".join([f"Vault {vault.path}", *report.lines(max_items=None)]) + "\n", encoding="utf-8"
    )
    return entries, report


def _mark_chapters(records: list[ParsedNote]) -> None:
    """Literature targets of `has_chapter` get role = chapter and their
    chapter_number (only among parsed notes; the Phase 2 loader derives them
    from :HAS_CHAPTER for the rest)."""
    by_path = {r.node.path: r.node for r in records}
    for r in records:
        for ch in r.chapters:
            target = by_path.get(ch.resolved_path or "")
            if ch.resolution != "note" or target is None or not isinstance(target, LiteratureNote):
                continue
            if target.role is None:
                target.role = "chapter"
            if target.role == "chapter" and target.chapter_number is None:
                target.chapter_number = ch.order
