"""Knowledge features (Phase 3, no LLM): most-wanted notes, orphans, reading gap,
open questions, hub notes, hierarchy, and inference-rule candidates.

`collect()` runs the named queries; the rest is pure, so it can be tested
without Neo4j. See specs/02-stat-report/spec.md.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from vaultgraph.analytics import hubs
from vaultgraph.graph.client import GraphClient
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


def collect(client: GraphClient, hub_limit: int = HUB_LIMIT) -> Knowledge:
    k = Knowledge(
        most_wanted=client.run_named("most_wanted"),
        orphans=client.run_named("orphans"),
        reading_gap=client.run_named("read_vs_written"),
        open_questions=client.run_named("open_questions"),
        hierarchy=build_hierarchy(client.run_named("hierarchy")),
    )
    for rule in RULES:
        k.rules[rule] = [{**r, "suggest": suggestion(rule, r["c"])} for r in client.run_named(f"rules/{rule}")]
    k.hubs = hubs.rank(client, limit=hub_limit)
    return k
