"""Markdown helpers shared by the reports: file names, anchors, tables."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

Rows = list[dict[str, Any]]

# Columns whose values are note paths, shown as file names.
PATH_COLUMNS = {"path", "source", "target", "a", "b", "c"}

HEADERS = {"path": "note", "a": "note A", "b": "via B", "suggest": "add to A", "in_links": "incoming links",
           "reach_2": "within 2 hops", "reach_3": "within 3 hops"}


def name(path: str) -> str:
    """A note's file name without its folder: `Literature/Deep Work.md` -> `Deep Work.md`."""
    return path.rsplit("/", 1)[-1]


def anchor(heading: str) -> str:
    """The link target of a `## heading`, as GitHub and VS Code build it."""
    slug = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return "#" + slug.replace(" ", "-")


def cell(v: Any, column: str = "", full_paths: bool = False) -> str:
    if v is None:
        v = ""
    elif isinstance(v, float):
        v = f"{v:.3f}"
    elif isinstance(v, list):
        v = ", ".join(name(x) if column in PATH_COLUMNS | {"paths"} and not full_paths else str(x) for x in v)
    elif column in PATH_COLUMNS and isinstance(v, str) and not full_paths:
        v = name(v)
    if column == "suggest":  # code, so it pastes as typed and isn't rendered as a link
        return f"`{v}`".replace("|", "\\|")
    return str(v).replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def table(rows: Rows, columns: list[str] | None = None, full_paths: bool = False) -> list[str]:
    if not rows:
        return ["None."]
    cols = columns or list(rows[0])
    heads = [c if full_paths else HEADERS.get(c, c) for c in cols]
    out = ["| " + " | ".join(heads) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    out += ["| " + " | ".join(cell(r.get(c), c, full_paths) for c in cols) + " |" for r in rows]
    return out


def header(title: str, vault: Path | str | None, last_synced_at: datetime | None, now: datetime) -> list[str]:
    """The title and the generated / vault / last sync lines at the top of each report."""
    last = f"{last_synced_at:%Y-%m-%d %H:%M} UTC" if last_synced_at else "never"
    return [f"# {title}", "", f"- Generated: {now:%Y-%m-%d %H:%M} UTC", f"- Vault: `{vault}`", f"- Last sync: {last}"]


def write(text: str, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
