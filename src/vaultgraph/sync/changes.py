"""Decide what changed since the last sync, using Neo4j as the only record.

Two steps, because the body hash is only known after parsing:
1. `plan()` uses paths and mtimes to pick the notes to read.
2. `classify()` uses the parsed body hashes to tell modified from unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from vaultgraph.models.domain import Status, StoredNote
from vaultgraph.text import key, note_title
from vaultgraph.vault.scanner import VaultFile

MTIME_TOLERANCE_S = 0.001


def same_mtime(a: datetime | None, b: datetime | None) -> bool:
    if a is None or b is None:
        return False
    return abs((a - b).total_seconds()) < MTIME_TOLERANCE_S


@dataclass
class ChangePlan:
    new: list[str] = field(default_factory=list)
    touched: list[str] = field(default_factory=list)  # existing, mtime changed (or --full)
    skipped: list[str] = field(default_factory=list)  # existing, mtime unchanged: not read
    removed: list[str] = field(default_factory=list)
    affected: list[str] = field(default_factory=list)  # links must be re-resolved

    @property
    def to_parse(self) -> list[str]:
        """New, touched, and affected notes, in a stable order."""
        seen = dict.fromkeys(self.new + self.touched + self.affected)
        return list(seen)


def plan(notes: list[VaultFile], stored: dict[str, StoredNote], full: bool = False) -> ChangePlan:
    p = ChangePlan()
    on_disk = {f.path: f for f in notes}
    for path, f in on_disk.items():
        s = stored.get(path)
        if s is None:
            p.new.append(path)
        elif full or not same_mtime(f.mtime, s.mtime):
            p.touched.append(path)
        else:
            p.skipped.append(path)
    p.removed = sorted(path for path in stored if path not in on_disk)
    affected = affected_by(p.new, p.removed, stored)
    p.affected = sorted(a for a in affected if a in on_disk and a not in p.new and a not in p.touched)
    # An affected note is read again, so it is no longer skipped.
    rereads = set(p.affected)
    p.skipped = [s for s in p.skipped if s not in rereads]
    return p


def affected_by(new: list[str], removed: list[str], stored: dict[str, StoredNote]) -> set[str]:
    """Stored notes whose link resolution changes because notes appeared or disappeared.

    - A new note: notes whose `unresolved_targets` hold its title (or a path form of it).
    - A removed note: notes that had a `:LINKS_TO` or frontmatter edge into it.
    """
    out: set[str] = set()
    new_keys: set[str] = set()
    for path in new:
        new_keys.add(key(note_title(path)))
        new_keys.add(key(path[:-3] if path.lower().endswith(".md") else path))
    removed_set = set(removed)
    for s in stored.values():
        if s.path in removed_set:
            continue
        if new_keys and any(_matches(t, new_keys) for t in s.unresolved_targets):
            out.add(s.path)
        elif removed_set and removed_set.intersection(s.links_to):
            out.add(s.path)
    return out


def _matches(target_key: str, new_keys: set[str]) -> bool:
    if target_key in new_keys:
        return True
    # "folder/name" written in the link, matched against a path suffix.
    return "/" in target_key and any(k.endswith("/" + target_key) for k in new_keys)


def classify(path: str, new_hash: str, plan_: ChangePlan, stored: dict[str, StoredNote]) -> Status:
    if path in plan_.new:
        return "new"
    old = stored.get(path)
    if old is None:
        return "new"
    return "unchanged" if old.body_hash == new_hash else "modified"
