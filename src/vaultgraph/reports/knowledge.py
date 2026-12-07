"""Knowledge report (Phase 3, no LLM), as `output/knowledge.md`: most-wanted
notes, orphans, reading gap, open questions, hub notes, hierarchy, and
inference-rule candidates.

Each feature has one function that runs its named query; `collect()` calls them
all. Hierarchy building, rule suggestions, and rendering are pure, so they can
be tested without Neo4j. See specs/02-stat-report/spec.md.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vaultgraph.analytics import hubs
from vaultgraph.config import Settings
from vaultgraph.graph.client import GraphClient
from vaultgraph.reports import markdown as md
from vaultgraph.reports.graph_health import last_synced
from vaultgraph.text import note_title

Rows = list[dict[str, Any]]

MAX_DEPTH = 10
HUB_LIMIT = 50

# rule -> (title, pattern, relation key suggested in note A)
RULES: dict[str, tuple[str, str, str]] = {
    "instance_belong": ("Instance belongs where its class belongs", "A instance-of B, B belong-to C", "belong-to"),
    "belong_chain": ("Belonging is transitive", "A belong-to B, B belong-to C", "belong-to"),
    "lead_chain": ("Causes chain", "A lead-to B, B lead-to C", "lead-to"),
}

HIERARCHY_RELATIONS = {"BELONG_TO": "belong-to", "INSTANCE_OF": "instance-of"}


@dataclass
class TreeNode:
    path: str
    relation: str | None = None  # relation to the parent; None for a root
    children: list[TreeNode] = field(default_factory=list)


@dataclass
class Hierarchy:
    edges: Rows = field(default_factory=list)  # child, relation, parent
    roots: list[TreeNode] = field(default_factory=list)
    cycles: list[list[str]] = field(default_factory=list)
    several_parents: dict[str, list[str]] = field(default_factory=dict)  # child -> its BELONG_TO parents


@dataclass
class Knowledge:
    vault: Path | None = None
    last_synced_at: datetime | None = None
    most_wanted: Rows = field(default_factory=list)
    orphans: Rows = field(default_factory=list)
    reading_gap: Rows = field(default_factory=list)
    open_questions: Rows = field(default_factory=list)
    hubs: hubs.Hubs = field(default_factory=hubs.Hubs)
    hierarchy: Hierarchy = field(default_factory=Hierarchy)
    rules: dict[str, Rows] = field(default_factory=dict)  # rule -> rows with a, b, c, suggest

    @property
    def rule_candidates(self) -> int:
        return sum(len(rows) for rows in self.rules.values())


# --- Hierarchy -----------------------------------------------------------------


def build_hierarchy(edges: Rows) -> Hierarchy:
    children: dict[str, list[tuple[str, str]]] = defaultdict(list)
    parents: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for e in edges:
        children[e["parent"]].append((e["child"], e["relation"]))
        parents[e["child"]].append((e["parent"], e["relation"]))

    def subtree(path: str, relation: str | None, seen: tuple[str, ...]) -> TreeNode:
        node = TreeNode(path, relation)
        if len(seen) < MAX_DEPTH:
            for child, rel in sorted(children.get(path, [])):
                if child not in seen:  # a cycle below a root stops here
                    node.children.append(subtree(child, rel, (*seen, child)))
        return node

    roots = sorted(p for p in children if p not in parents)
    several = {
        c: sorted(p for p, rel in ps if rel == "BELONG_TO")
        for c, ps in parents.items()
        if sum(rel == "BELONG_TO" for _, rel in ps) > 1
    }
    return Hierarchy(
        edges=edges,
        roots=[subtree(r, None, (r,)) for r in roots],
        cycles=find_cycles(edges),
        several_parents=dict(sorted(several.items())),
    )


def find_cycles(edges: Rows, limit: int = 100) -> list[list[str]]:
    """Simple cycles along child -> parent edges, each starting at its smallest path."""
    up: dict[str, set[str]] = defaultdict(set)
    for e in edges:
        up[e["child"]].add(e["parent"])
    found: list[list[str]] = []
    for start in sorted(up):
        stack = [(start, [start])]
        while stack and len(found) < limit:
            node, path = stack.pop()
            for nxt in sorted(up.get(node, ())):
                if nxt == start:
                    found.append(path)
                elif nxt > start and nxt not in path and len(path) < MAX_DEPTH:
                    stack.append((nxt, [*path, nxt]))
    return sorted(found)


# --- Rules -----------------------------------------------------------------------


def suggestion(rule: str, c_path: str) -> str:
    """The line to paste into note A, e.g. `(belong-to:: [[Plant Biology]])`."""
    return f"({RULES[rule][2]}:: [[{note_title(c_path)}]])"


# --- Collection ----------------------------------------------------------------


def most_wanted(client: GraphClient) -> Rows:
    return client.run_named("knowledge/most_wanted")


def orphans(client: GraphClient) -> Rows:
    return client.run_named("knowledge/orphans")


def reading_gap(client: GraphClient) -> Rows:
    return client.run_named("knowledge/read_vs_written")


def open_questions(client: GraphClient) -> Rows:
    return client.run_named("knowledge/open_questions")


def hierarchy(client: GraphClient) -> Hierarchy:
    return build_hierarchy(client.run_named("knowledge/hierarchy"))


def rule_candidates(client: GraphClient) -> dict[str, Rows]:
    return {
        rule: [{**r, "suggest": suggestion(rule, r["c"])} for r in client.run_named(f"rules/{rule}")]
        for rule in RULES
    }


def collect(client: GraphClient, settings: Settings, hub_limit: int = HUB_LIMIT) -> Knowledge:
    return Knowledge(
        vault=settings.vault.path,
        last_synced_at=last_synced(client),
        most_wanted=most_wanted(client),
        orphans=orphans(client),
        reading_gap=reading_gap(client),
        open_questions=open_questions(client),
        hierarchy=hierarchy(client),
        rules=rule_candidates(client),
        hubs=hubs.rank(client, limit=hub_limit),
    )


# --- Markdown ------------------------------------------------------------------

SECTIONS = {
    "most_wanted": "Most-wanted notes",
    "orphans": "Orphans",
    "reading_gap": "Reading gap",
    "open_questions": "Open questions",
    "hubs": "Hub notes",
    "hierarchy": "Hierarchy",
    "rules": "Rule candidates",
}


def _with_content(rows: Rows) -> Rows:
    return [r for r in rows if not r["empty"]]


def _empty(rows: Rows) -> Rows:
    return [r for r in rows if r["empty"]]


def _names(rows: Rows) -> list[str]:
    return [f"- {md.cell(r['path'], 'path')}" for r in rows] or ["None."]


def _tree(node: TreeNode, depth: int = 0) -> list[str]:
    rel = f" ({HIERARCHY_RELATIONS.get(node.relation, node.relation)})" if node.relation else ""
    out = [f"{'  ' * depth}- {md.cell(node.path, 'path')}{rel}"]
    for child in node.children:
        out += _tree(child, depth + 1)
    return out


def render(k: Knowledge, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    hier_problems = len(k.hierarchy.cycles) + len(k.hierarchy.several_parents)

    def link(key: str) -> str:
        return f"[{SECTIONS[key]}]({md.anchor(SECTIONS[key])})"

    out = [
        *md.header("Knowledge", k.vault, k.last_synced_at, now),
        "",
        "## Summary",
        "",
        f"- {link('most_wanted')}: {len(k.most_wanted)}",
        f"- {link('orphans')}: {len(k.orphans)} ({len(_empty(k.orphans))} empty)",
        f"- {link('reading_gap')}: {len(k.reading_gap)} ({len(_empty(k.reading_gap))} not started)",
        f"- {link('open_questions')}: {len(k.open_questions)}",
        f"- {link('hubs')}: " + (k.hubs.error or f"top {len(k.hubs.rows)}"),
        (
            f"- {link('hierarchy')}: {len(k.hierarchy.edges)} edges, "
            f"{len(k.hierarchy.roots)} roots, {hier_problems} problems"
        ),
        f"- {link('rules')}: {k.rule_candidates}",
    ]

    out += ["", f"## {SECTIONS['most_wanted']}", "", "Notes that don't exist yet, by how many notes link to them.", ""]
    for r in k.most_wanted:
        out.append(f"- **{md.cell(r['target'])}** ({r['notes']})")
        out += [f"  - {md.cell(src, 'source')}" for src in r["sources"]]
    if not k.most_wanted:
        out.append("None.")

    out += ["", f"## {SECTIONS['orphans']}", "", "Notes with no edge to or from another note, the most words first.", ""]
    out += md.table(_with_content(k.orphans), ["path", "label", "subtype", "words"])
    out += ["", f"### Empty orphans ({len(_empty(k.orphans))})", "", *_names(_empty(k.orphans))]

    out += ["", f"## {SECTIONS['reading_gap']}", "", "Literature notes with no linked Evergreen note.", ""]
    out += md.table(_with_content(k.reading_gap), ["path", "subtype", "status", "words"])
    out += ["", f"### Not started ({len(_empty(k.reading_gap))})", "", *_names(_empty(k.reading_gap))]

    out += ["", f"## {SECTIONS['open_questions']}", "",
            "`question` notes with no linked `argument` or `theory` note.", ""]
    out += md.table(k.open_questions, ["path", "links", "words"])

    out += ["", f"## {SECTIONS['hubs']}", ""]
    if k.hubs.error:
        out.append(f"{k.hubs.error}.")
    else:
        out += [f"Top {len(k.hubs.rows)} by PageRank over `LINKS_TO`, weighted by link count. "
                "The hop columns count the distinct notes that link here within 2 and 3 hops.", ""]
        out += md.table(k.hubs.rows, ["rank", "path", "label", "score", "in_links", "reach_2", "reach_3"])

    out += ["", f"## {SECTIONS['hierarchy']}", "", "`belong-to` and `instance-of` relations.", "", "### Problems", ""]
    problems = [f"- Cycle: {' → '.join(md.name(p) for p in c)} → {md.name(c[0])}" for c in k.hierarchy.cycles]
    problems += [
        f"- Several parents: {md.name(c)} belongs to {', '.join(md.name(p) for p in ps)}"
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
        out += [f"### {title} ({len(rows)})", "", f"{pattern}.", "", *md.table(rows, ["a", "b", "suggest"]), ""]
    return "\n".join(out).rstrip("\n") + "\n"


def write(k: Knowledge, path: Path) -> Path:
    return md.write(render(k), path)
