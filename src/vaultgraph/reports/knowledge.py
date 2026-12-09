"""Knowledge features (Phase 3, no LLM): most-wanted notes, orphans, reading gap,
open questions, hub notes, hierarchy, and inference-rule candidates.

Each feature has one function that runs its named query; `collect()` calls them
all, and `summary()` counts what it found. Hierarchy building, filtering it to one
note, and rule suggestions are pure, so they can be tested without Neo4j. The
Pydantic models are the records the API and the MCP server return.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from vaultgraph.analytics import hubs
from vaultgraph.config import Settings
from vaultgraph.graph.client import GraphClient
from vaultgraph.reports.graph_health import last_synced
from vaultgraph.suggestions import missing_links as ml
from vaultgraph.text import note_title

if TYPE_CHECKING:
    from vaultgraph.runtime import Runtime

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
class Branch:
    path: str
    relation: str | None = None  # relation to the parent; None for a root
    children: list[Branch] = field(default_factory=list)


@dataclass
class Forest:
    edges: Rows = field(default_factory=list)  # child, relation, parent
    roots: list[Branch] = field(default_factory=list)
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
    hierarchy: Forest = field(default_factory=Forest)
    rules: dict[str, Rows] = field(default_factory=dict)  # rule -> rows with a, b, c, suggest

    @property
    def rule_candidates(self) -> int:
        return sum(len(rows) for rows in self.rules.values())


# --- Records ---------------------------------------------------------------------


class KnowledgeSummary(BaseModel):
    """A count for each knowledge feature, with the non-empty counts the tabs show first."""

    last_synced_at: datetime | None
    most_wanted: int
    orphans: int
    orphans_empty: int
    reading_gap: int
    reading_gap_not_started: int
    open_questions: int
    hubs: int
    hubs_error: str | None
    hierarchy_edges: int
    hierarchy_roots: int
    hierarchy_problems: int
    rule_candidates: int
    missing_links: int | None = None  # None without a vector index


class MostWantedRow(BaseModel):
    target: str
    notes: int
    sources: list[str]


class OrphanRow(BaseModel):
    path: str
    label: str | None
    subtype: str | None
    words: int
    empty: bool


class ReadingGapRow(BaseModel):
    path: str
    subtype: str | None
    status: str | None
    words: int
    empty: bool
    blocks: int  # blocks of its Content (chunking.split_by_block), 0 before the first embed
    linked_blocks: int  # those linking a note of a blocks.to entity


class OpenQuestionRow(BaseModel):
    path: str
    links: int
    words: int


class HubRow(BaseModel):
    rank: int
    path: str
    label: str | None
    score: float
    in_links: int
    reach_2: int  # distinct notes linking here within 2 hops
    reach_3: int  # ... within 3 hops


class Hubs(BaseModel):
    rows: list[HubRow]
    error: str | None = None


class TreeNode(BaseModel):
    path: str
    relation: str | None  # to the parent: "belong-to" or "instance-of"; None for a root
    children: list[TreeNode]


class SeveralParents(BaseModel):
    path: str
    parents: list[str]


class HierarchyEdge(BaseModel):
    child: str
    relation: str
    parent: str


class Hierarchy(BaseModel):
    roots: list[TreeNode]
    cycles: list[list[str]]
    several_parents: list[SeveralParents]
    edges: list[HierarchyEdge]


class RuleRow(BaseModel):
    a: str
    b: str
    c: str
    suggest: str  # the line to paste into note A


class Rule(BaseModel):
    rule: str
    title: str
    pattern: str
    relation: str
    rows: list[RuleRow]


# --- Hierarchy -----------------------------------------------------------------


def build_hierarchy(edges: Rows) -> Forest:
    children: dict[str, list[tuple[str, str]]] = defaultdict(list)
    parents: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for e in edges:
        children[e["parent"]].append((e["child"], e["relation"]))
        parents[e["child"]].append((e["parent"], e["relation"]))

    def subtree(path: str, relation: str | None, seen: tuple[str, ...]) -> Branch:
        node = Branch(path, relation)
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
    return Forest(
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


def contains(node: Branch, path: str) -> bool:
    return node.path == path or any(contains(c, path) for c in node.children)


def tree(node: Branch) -> TreeNode:
    rel = HIERARCHY_RELATIONS.get(node.relation, node.relation) if node.relation else None
    return TreeNode(path=node.path, relation=rel, children=[tree(c) for c in node.children])


def around(found: Forest, path: str | None = None) -> Hierarchy:
    """The hierarchy as a record; with `path`, only the trees, cycles, parents, and edges that hold that note."""
    return Hierarchy(
        roots=[tree(r) for r in found.roots if path is None or contains(r, path)],
        cycles=[c for c in found.cycles if path is None or path in c],
        several_parents=[
            SeveralParents(path=c, parents=ps) for c, ps in found.several_parents.items()
            if path is None or path == c or path in ps
        ],
        edges=[HierarchyEdge(**e) for e in found.edges if path is None or path in (e["child"], e["parent"])],
    )


# --- Rules -----------------------------------------------------------------------


def suggestion(rule: str, c_path: str) -> str:
    """The line to paste into note A, e.g. `(belong-to:: [[Plant Biology]])`."""
    return f"({RULES[rule][2]}:: [[{note_title(c_path)}]])"


# --- Collection ----------------------------------------------------------------


def most_wanted(client: GraphClient) -> Rows:
    return client.run_named("knowledge/most_wanted")


def orphans(client: GraphClient, include_empty: bool = True) -> Rows:
    rows = client.run_named("knowledge/orphans")
    return rows if include_empty else [r for r in rows if not r["empty"]]


def reading_gap(client: GraphClient, settings: Settings) -> Rows:
    """Literature notes with no Evergreen link, and every Literature note with blocks to review."""
    return client.run_named("knowledge/reading_gap", to=settings.blocks.to)


def open_questions(client: GraphClient) -> Rows:
    return client.run_named("knowledge/open_questions")


def forest(client: GraphClient) -> Forest:
    return build_hierarchy(client.run_named("knowledge/hierarchy"))


def hierarchy(client: GraphClient, path: str | None = None) -> Hierarchy:
    """The belong-to and instance-of trees; with `path`, only those around that note."""
    return around(forest(client), path)


def hub_notes(client: GraphClient, limit: int = HUB_LIMIT) -> Hubs:
    h = hubs.rank(client, limit=limit)
    return Hubs(rows=h.rows, error=h.error)


def rule_candidates(client: GraphClient) -> dict[str, Rows]:
    return {
        rule: [{**r, "suggest": suggestion(rule, r["c"])} for r in client.run_named(f"rules/{rule}")]
        for rule in RULES
    }


def rules(client: GraphClient) -> list[Rule]:
    """Every rule with the relations it suggests, the rules that found none included."""
    found = rule_candidates(client)
    return [
        Rule(rule=rule, title=title, pattern=pattern, relation=relation, rows=found.get(rule, []))
        for rule, (title, pattern, relation) in RULES.items()
    ]


def collect(client: GraphClient, settings: Settings, hub_limit: int = HUB_LIMIT) -> Knowledge:
    return Knowledge(
        vault=settings.vault.path,
        last_synced_at=last_synced(client),
        most_wanted=most_wanted(client),
        orphans=orphans(client),
        reading_gap=reading_gap(client, settings),
        open_questions=open_questions(client),
        hierarchy=forest(client),
        rules=rule_candidates(client),
        hubs=hubs.rank(client, limit=hub_limit),
    )



def summary(client: GraphClient, settings: Settings, missing_links: int | None = None) -> KnowledgeSummary:
    """A count for each feature. `missing_links` is counted by the caller, which caches the
    all-pairs pass behind it; None without a vector index."""
    k = collect(client, settings)
    return KnowledgeSummary(
        last_synced_at=k.last_synced_at,
        most_wanted=len(k.most_wanted),
        orphans=len(k.orphans),
        orphans_empty=sum(r["empty"] for r in k.orphans),
        reading_gap=len(k.reading_gap),
        reading_gap_not_started=sum(r["empty"] for r in k.reading_gap),
        open_questions=len(k.open_questions),
        hubs=len(k.hubs.rows),
        hubs_error=k.hubs.error,
        hierarchy_edges=len(k.hierarchy.edges),
        hierarchy_roots=len(k.hierarchy.roots),
        hierarchy_problems=len(k.hierarchy.cycles) + len(k.hierarchy.several_parents),
        rule_candidates=k.rule_candidates,
        missing_links=missing_links,
    )


def current_summary(rt: Runtime) -> KnowledgeSummary:
    """The summary with the missing links counted from the process's cached all-pairs pass."""
    count = len(ml.missing_link_pairs(rt)) if ml.has_index(rt.client) else None
    return summary(rt.client, rt.settings, count)
