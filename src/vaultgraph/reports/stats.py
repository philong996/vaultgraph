"""Stats report: graph health and knowledge features, as one `output/stats.md`.

Graph health queries live in `queries/stats/`; a check passes when it returns
no rows. Knowledge features are in `reports/knowledge.py`. The results are only
written to the file. See specs/02-stat-report/spec.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vaultgraph.config import Settings
from vaultgraph.graph.client import GraphClient
from vaultgraph.graph.rows import LINKS_TO
from vaultgraph.reports import knowledge
from vaultgraph.reports.knowledge import RULES, Knowledge, TreeNode
from vaultgraph.text import relation_type

Rows = list[dict[str, Any]]

CHECKS = {
    "check_entity_labels": "Notes without exactly one entity label",
    "check_missing_links_to": "Typed relations or frontmatter edges without a matching LINKS_TO",
    "check_self_loops": "Self-loops",
    "check_unknown_edge_types": "Edge types outside LINKS_TO, the vocabulary, and the frontmatter edges",
}

# Columns whose values are note paths, shown as file names.
PATH_COLUMNS = {"path", "source", "target", "a", "b", "c"}


@dataclass
class Stats:
    vault: Path | None = None
    last_synced_at: datetime | None = None
    totals: dict[str, Any] = field(default_factory=dict)
    by_label: Rows = field(default_factory=list)
    by_subtype: Rows = field(default_factory=list)
    edges: Rows = field(default_factory=list)
    unresolved_distinct: int = 0
    checks: dict[str, Rows] = field(default_factory=dict)
    duplicate_titles: Rows = field(default_factory=list)
    knowledge: Knowledge = field(default_factory=Knowledge)

    @property
    def failed_checks(self) -> dict[str, int]:
        """Check title -> failing rows, for the checks that failed."""
        return {CHECKS[name]: len(rows) for name, rows in self.checks.items() if rows}


def edge_types(settings: Settings) -> list[str]:
    """Every allowed note-to-note edge type: LINKS_TO, the vocabulary, and the frontmatter edges."""
    frontmatter = {e.type for e in settings.relations.frontmatter_edges}
    vocabulary = {relation_type(v) for v in settings.relations.vocabulary}
    return sorted({LINKS_TO} | vocabulary | frontmatter)


def collect(client: GraphClient, settings: Settings) -> Stats:
    def q(name: str, **params: Any) -> Rows:
        return client.run_named(f"stats/{name}", **params)

    last = q("last_synced")[0]["last_synced_at"]
    s = Stats(
        vault=settings.vault.path,
        last_synced_at=last.to_native() if hasattr(last, "to_native") else last,
        totals=q("note_totals")[0],
        by_label=q("notes_by_label"),
        by_subtype=q("notes_by_subtype"),
        edges=q("edges_by_type"),
        unresolved_distinct=q("unresolved_distinct")[0]["targets"],
        duplicate_titles=q("look_duplicate_titles"),
    )
    params = {"check_unknown_edge_types": {"allowed": edge_types(settings)}}
    s.checks = {name: q(name, **params.get(name, {})) for name in CHECKS}
    s.knowledge = knowledge.collect(client)
    return s


# --- Markdown ------------------------------------------------------------------


def name(path: str) -> str:
    """A note's file name without its folder: `Literature/Deep Work.md` -> `Deep Work.md`."""
    return path.rsplit("/", 1)[-1]


def anchor(heading: str) -> str:
    """The link target of a `## heading`, as GitHub and VS Code build it."""
    slug = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return "#" + slug.replace(" ", "-")


def _cell(v: Any, column: str = "", full_paths: bool = False) -> str:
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


HEADERS = {"path": "note", "a": "note A", "b": "via B", "suggest": "add to A", "in_links": "incoming links"}


def _table(rows: Rows, columns: list[str] | None = None, full_paths: bool = False) -> list[str]:
    if not rows:
        return ["None."]
    cols = columns or list(rows[0])
    heads = [c if full_paths else HEADERS.get(c, c) for c in cols]
    out = ["| " + " | ".join(heads) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    out += ["| " + " | ".join(_cell(r.get(c), c, full_paths) for c in cols) + " |" for r in rows]
    return out


def _with_content(rows: Rows) -> Rows:
    return [r for r in rows if not r["empty"]]


def _empty(rows: Rows) -> Rows:
    return [r for r in rows if r["empty"]]


def _names(rows: Rows) -> list[str]:
    return [f"- {_cell(r['path'], 'path')}" for r in rows] or ["None."]


def _tree(node: TreeNode, depth: int = 0) -> list[str]:
    rel = f" ({knowledge.HIERARCHY_RELATIONS.get(node.relation, node.relation)})" if node.relation else ""
    out = [f"{'  ' * depth}- {_cell(node.path, 'path')}{rel}"]
    for child in node.children:
        out += _tree(child, depth + 1)
    return out


SECTIONS = {
    "most_wanted": "Most-wanted notes",
    "orphans": "Orphans",
    "reading_gap": "Reading gap",
    "open_questions": "Open questions",
    "hubs": "Hub notes",
    "hierarchy": "Hierarchy",
    "rules": "Rule candidates",
}


def render(s: Stats, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    k = s.knowledge
    edges_total = sum(r["edges"] for r in s.edges)
    passed = sum(not rows for rows in s.checks.values())
    last = f"{s.last_synced_at:%Y-%m-%d %H:%M} UTC" if s.last_synced_at else "never"
    hier_problems = len(k.hierarchy.cycles) + len(k.hierarchy.several_parents)

    def link(key: str, text: str) -> str:
        return f"[{text}]({anchor(SECTIONS[key])})"

    out = [
        "# Graph stats",
        "",
        f"- Generated: {now:%Y-%m-%d %H:%M} UTC",
        f"- Vault: `{s.vault}`",
        f"- Last sync: {last}",
        "",
        "## Summary",
        "",
        f"- Notes: {s.totals.get('notes', 0)} ({s.totals.get('empty_notes', 0)} empty)",
        f"- Edges: {edges_total}",
        f"- Distinct unresolved targets: {s.unresolved_distinct}",
        f"- Checks: {passed} of {len(s.checks)} passed",
        f"- {link('most_wanted', 'Most-wanted notes')}: {len(k.most_wanted)}",
        f"- {link('orphans', 'Orphans')}: {len(k.orphans)} ({len(_empty(k.orphans))} empty)",
        f"- {link('reading_gap', 'Reading gap')}: {len(k.reading_gap)} ({len(_empty(k.reading_gap))} not started)",
        f"- {link('open_questions', 'Open questions')}: {len(k.open_questions)}",
        f"- {link('hubs', 'Hub notes')}: " + (k.hubs.error or f"top {len(k.hubs.rows)}"),
        (
            f"- {link('hierarchy', 'Hierarchy')}: {len(k.hierarchy.edges)} edges, "
            f"{len(k.hierarchy.roots)} roots, {hier_problems} problems"
        ),
        f"- {link('rules', 'Rule candidates')}: {k.rule_candidates}",
        "",
        "## Graph health",
        "",
        "### Notes by label",
        "",
        *_table(s.by_label),
        "",
        "### Notes by label and subtype",
        "",
        *_table(s.by_subtype),
        "",
        "### Edges by type",
        "",
        "`link_count` is the sum of `count` (only `LINKS_TO` has it).",
        "",
        *_table(s.edges),
        "",
        "### Checks",
        "",
        "Each should be empty.",
    ]
    for check, title in CHECKS.items():
        rows = s.checks.get(check, [])
        out += ["", f"#### {'PASS' if not rows else 'FAIL'}: {title}", "", *_table(rows)]
    out += ["", f"### Duplicate titles ({len(s.duplicate_titles)})", "", *_table(s.duplicate_titles, full_paths=True)]

    out += ["", f"## {SECTIONS['most_wanted']}", "", "Notes that don't exist yet, by how many notes link to them.", ""]
    for r in k.most_wanted:
        out.append(f"- **{_cell(r['target'])}** ({r['notes']})")
        out += [f"  - {_cell(src, 'source')}" for src in r["sources"]]
    if not k.most_wanted:
        out.append("None.")

    out += ["", f"## {SECTIONS['orphans']}", "", "Notes with no edge to or from another note, the most words first.", ""]
    out += _table(_with_content(k.orphans), ["path", "label", "subtype", "words"])
    out += ["", f"### Empty orphans ({len(_empty(k.orphans))})", "", *_names(_empty(k.orphans))]

    out += ["", f"## {SECTIONS['reading_gap']}", "", "Literature notes with no linked Evergreen note.", ""]
    out += _table(_with_content(k.reading_gap), ["path", "subtype", "status", "words"])
    out += ["", f"### Not started ({len(_empty(k.reading_gap))})", "", *_names(_empty(k.reading_gap))]

    out += ["", f"## {SECTIONS['open_questions']}", "",
            "`question` notes with no linked `argument` or `theory` note.", ""]
    out += _table(k.open_questions, ["path", "links", "words"])

    out += ["", f"## {SECTIONS['hubs']}", ""]
    if k.hubs.error:
        out.append(f"{k.hubs.error}.")
    else:
        out += [f"Top {len(k.hubs.rows)} by PageRank over `LINKS_TO`, weighted by link count.", ""]
        out += _table(k.hubs.rows, ["rank", "path", "label", "score", "in_links"])

    out += ["", f"## {SECTIONS['hierarchy']}", "", "`belong-to` and `instance-of` relations.", "", "### Problems", ""]
    problems = [f"- Cycle: {' → '.join(name(p) for p in c)} → {name(c[0])}" for c in k.hierarchy.cycles]
    problems += [
        f"- Several parents: {name(c)} belongs to {', '.join(name(p) for p in ps)}"
        for c, ps in k.hierarchy.several_parents.items()
    ]
    out += problems or ["None."]
    out += ["", f"### Trees ({len(k.hierarchy.roots)})", ""]
    for root in k.hierarchy.roots:
        out += _tree(root)
    if not k.hierarchy.roots:
        out.append("None.")

    out += ["", f"## {SECTIONS['rules']}", "",
            "Typed relations that follow from existing ones. Nothing is written; paste the line into note A.", ""]
    for rule, (title, pattern, _) in RULES.items():
        rows = k.rules.get(rule, [])
        out += [f"### {title} ({len(rows)})", "", f"{pattern}.", "", *_table(rows, ["a", "b", "suggest"]), ""]
    return "\n".join(out).rstrip("\n") + "\n"


def write(s: Stats, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(s), encoding="utf-8")
    return path
