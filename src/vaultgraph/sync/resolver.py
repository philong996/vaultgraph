"""Resolve link targets to note paths, the way Obsidian does.

- The target is the text before any `|`, `#` or `^` (already split by the parser).
- `[[Name]]` matches a file name; `[[folder/Name]]` matches a path (exact,
  then by suffix). Case-insensitive, NFC.
- Frontmatter aliases are not used: Obsidian doesn't resolve links by alias.
- Several files with the same name: the shortest path wins, then alphabetical.
- A target that is an excluded note or a non-note file is dropped and counted.
  A target with no file at all is kept in `unresolved_targets`.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from vaultgraph.models.domain import ParsedNote, Resolution, Resolved
from vaultgraph.text import key
from vaultgraph.vault.scanner import VaultFile


def _strip_md(p: str) -> str:
    return p[:-3] if p.lower().endswith(".md") else p


@dataclass
class TitleIndex:
    files: dict[str, VaultFile]  # path -> file
    by_name: dict[str, list[str]]  # key(name) -> paths, shortest first
    by_path: dict[str, str]  # key(path, .md stripped) -> path

    @classmethod
    def build(cls, files: list[VaultFile]) -> TitleIndex:
        by_name: dict[str, list[str]] = defaultdict(list)
        by_path: dict[str, str] = {}
        for f in files:
            stem = _strip_md(f.path) if f.is_markdown else f.path
            by_path[key(stem)] = f.path
            by_name[key(stem.rsplit("/", 1)[-1])].append(f.path)
        for paths in by_name.values():
            paths.sort(key=lambda p: (len(p), p))
        return cls({f.path: f for f in files}, dict(by_name), by_path)

    def lookup(self, target: str) -> str | None:
        k = key(_strip_md(target))
        if "/" in k:
            k = k.lstrip("/")
            if k in self.by_path:
                return self.by_path[k]
            suffix = [p for pk, p in self.by_path.items() if pk.endswith("/" + k)]
            return min(suffix, key=lambda p: (len(p), p)) if suffix else None
        paths = self.by_name.get(k)
        return paths[0] if paths else None

    def duplicate_titles(self) -> dict[str, list[str]]:
        """Note names shared by more than one included note."""
        out = {}
        for name, paths in self.by_name.items():
            notes = [p for p in paths if self.files[p].is_note]
            if len(notes) > 1:
                out[name] = notes
        return out


@dataclass
class ResolveStats:
    counts: Counter = field(default_factory=Counter)  # resolution -> count
    dropped_targets: Counter = field(default_factory=Counter)  # dropped target path -> count

    def merge(self, other: ResolveStats) -> None:
        self.counts.update(other.counts)
        self.dropped_targets.update(other.dropped_targets)


def resolve_target(index: TitleIndex, target: str, source_path: str) -> tuple[Resolution, str | None]:
    if not target:
        return "self", source_path
    path = index.lookup(target)
    if path is None:
        return "unresolved", None
    kind = index.files[path].kind
    if kind == "note":
        return "note", path
    return ("dropped_excluded" if kind == "excluded_note" else "dropped_non_note"), path


def resolve_record(record: ParsedNote, index: TitleIndex) -> ResolveStats:
    """Fill `resolution`/`resolved_path` on every link, and `unresolved_targets`."""
    stats = ResolveStats()
    unresolved: set[str] = set()
    items: list[Resolved] = [
        *record.links,
        *record.typed_relations,
        *record.chapters,
        *record.frontmatter_links,
    ]
    for item in items:
        target = item.target  # type: ignore[attr-defined]
        resolution, path = resolve_target(index, target, record.node.path)
        item.resolution = resolution
        # Set for dropped links too (the file they point at); check `resolution`.
        item.resolved_path = path
        if resolution == "unresolved":
            unresolved.add(key(target))
    # Count body links only once: typed relations and chapters are also in `links`.
    for prefix, group in (("", record.links), ("frontmatter_", record.frontmatter_links)):
        for item in group:
            stats.counts[prefix + item.resolution] += 1
            if item.resolution.startswith("dropped"):
                stats.dropped_targets[item.resolved_path] += 1
    record.node.unresolved_targets = sorted(unresolved)
    return stats
