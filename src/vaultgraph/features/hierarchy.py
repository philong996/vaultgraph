"""Hierarchy: the trees the belong-to, instance-of, and contribute-to relations build,
with their cycles and the notes that have several parents.

Building the trees and filtering them to one note are pure, so they can be tested
without Neo4j.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from pydantic import BaseModel

from vaultgraph.features.common import Rows
from vaultgraph.graph.client import GraphClient

MAX_DEPTH = 10

HIERARCHY_RELATIONS = {"BELONG_TO": "belong-to", "INSTANCE_OF": "instance-of", "CONTRIBUTE_TO": "contribute-to"}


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


# --- Records ---------------------------------------------------------------------


class TreeNode(BaseModel):
    path: str
    relation: str | None  # to the parent: "belong-to", "instance-of" or "contribute-to"; None for a root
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


# --- Building ------------------------------------------------------------------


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


# --- Collection ----------------------------------------------------------------


def forest(client: GraphClient) -> Forest:
    return build_hierarchy(client.run_named("hierarchy/edges"))


def hierarchy(client: GraphClient, path: str | None = None) -> Hierarchy:
    """The belong-to, instance-of, and contribute-to trees; with `path`, only those around that note."""
    return around(forest(client), path)
