"""List every file in the vault and classify it.

The full file list (not only included notes) is needed for link resolution:
a link to an image or to an excluded note must be dropped, not reported as a
note that doesn't exist yet.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Literal

from vaultgraph.text import nfc

FileKind = Literal["note", "excluded_note", "non_note"]


@dataclass(frozen=True)
class VaultFile:
    path: str  # vault-relative, NFC, "/" separated
    abs_path: Path  # real path on disk (may be NFD)
    kind: FileKind
    mtime: datetime

    @property
    def is_note(self) -> bool:
        return self.kind == "note"

    @property
    def is_markdown(self) -> bool:
        return self.path.lower().endswith(".md")


def classify(rel_path: str, include_folders: list[str], exclude: list[str]) -> FileKind:
    if not rel_path.lower().endswith(".md"):
        return "non_note"
    top = rel_path.split("/", 1)[0] if "/" in rel_path else ""
    if top not in {nfc(f) for f in include_folders}:
        return "excluded_note"
    name = rel_path.rsplit("/", 1)[-1]
    for pattern in exclude:
        pattern = nfc(pattern)
        if fnmatchcase(rel_path, pattern) or fnmatchcase(name, pattern):
            return "excluded_note"
    return "note"


def scan(vault: Path, include_folders: list[str], exclude: list[str]) -> list[VaultFile]:
    """Walk the vault, skipping dot-folders and dot-files like Obsidian does."""
    files: list[VaultFile] = []
    for root, dirs, names in os.walk(vault):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(names):
            if name.startswith("."):
                continue
            abs_path = Path(root) / name
            rel = nfc(abs_path.relative_to(vault).as_posix())
            mtime = datetime.fromtimestamp(abs_path.stat().st_mtime, tz=timezone.utc)
            files.append(VaultFile(rel, abs_path, classify(rel, include_folders, exclude), mtime))
    return files
