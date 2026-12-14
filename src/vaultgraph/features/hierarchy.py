"""Hierarchy: the trees the configured relations (`relations.hierarchy`) build, child -> parent.

Three feature functions share one `Forest`:
- `hierarchy_index()`: one row per tree, with its size and depth, and the cycles.
- `hierarchy_focus()`: one note's place, meaning every path from a root down to it (one per
  tree, more when it has two parents in a tree), its ancestors and siblings on each path,
  and the notes below it.
- `hierarchy_search()`: notes by title for the Hierarchy's search box, each with its place.

A note may have several parents, in one tree or in several; that is not a problem. The one
health check is cycles: a cycle with no root above it can't be drawn as a tree.

Sizes, depths, and paths are computed here, so a client never needs a whole tree. The
building is pure, so it can be tested without Neo4j.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property

from pydantic import BaseModel

from vaultgraph.config import Settings
from vaultgraph.features.common import NoteRef, Rows, native, ref_of
from vaultgraph.features.find import find_rank
from vaultgraph.graph.client import GraphClient
from vaultgraph.text import note_title, plain, relation_name, words

MAX_DEPTH = 10  # the longest path followed, up or down
MAX_PATHS = 50  # paths from the roots to one note


# --- Records ---------------------------------------------------------------------


class TreeRow(BaseModel):
    root: str
    relations: list[str]  # the relations used in the tree, in config order
    size: int  # distinct notes below the root
    depth: int  # the deepest level; the root is level 0
    changed: datetime | None  # the newest mtime among the tree's notes


class HierarchyIndex(BaseModel):
    relations: list[str]  # the configured relations
    cycles: list[list[str]]
    trees: list[TreeRow]  # largest first, then by root title


class Sibling(BaseModel):
    path: str
    relation: str  # to the shared parent


class Ancestor(BaseModel):
    path: str
    level: int
    relation: str | None  # to its parent on the path; None for the root
    siblings: list[Sibling]  # the other children of its parent; none for the root


class TreePath(BaseModel):
    root: str
    level: int  # the note's level on this path
    tree_size: int
    tree_depth: int
    ancestors: list[Ancestor]  # root first, without the note; empty when the note is the root
    note_relation: str | None  # the note's relation to its parent on this path
    siblings: list[Sibling]  # the note's siblings on this path


class Below(BaseModel):
    path: str
    relation: str  # to its parent
    level: int  # levels below the focused note: its children are 1
    size: int  # distinct notes below it
    truncated: bool  # it has children past the depth asked for; `children` is then empty
    children: list[Below]


class HierarchyFocus(BaseModel):
    path: str
    paths: list[TreePath]  # the default tree first
    selected: int | None  # index into `paths`; None when the note is in no tree
    size: int  # distinct notes below the note
    relations_below: dict[str, int]  # edges below the note, at any depth, per relation
    below: list[Below]  # down to the depth asked for
    cycles: list[list[str]]  # the cycles that hold the note


class HierarchyHit(NoteRef):
    trees: int  # how many trees hold the note
    is_root: bool
    size: int
    root: str | None  # the note's default tree
    level: int | None  # its level there (the shortest path)


# --- The forest ------------------------------------------------------------------


def title_key(path: str) -> tuple[str, str]:
    """A–Z by title, accents folded; the path breaks ties."""
    return plain(note_title(path)), path


@dataclass
class Forest:
    """The hierarchy edges, indexed. Two notes joined by two relations keep one edge, the
    relation first in config order, so each step of a path has one relation."""

    relations: list[str]  # configured, as the vault writes them
    edges: list[tuple[str, str, str]] = field(default_factory=list)  # child, relation, parent
    mtime: dict[str, datetime | None] = field(default_factory=dict)

    @cached_property
    def up(self) -> dict[str, list[tuple[str, str]]]:
        out: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for c, rel, p in self.edges:
            out[c].append((p, rel))
        return out

    @cached_property
    def down(self) -> dict[str, list[tuple[str, str]]]:
        out: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for c, rel, p in self.edges:
            out[p].append((c, rel))
        for kids in out.values():
            kids.sort(key=lambda k: title_key(k[0]))
        return out

    @cached_property
    def relation_of(self) -> dict[tuple[str, str], str]:
        return {(c, p): rel for c, rel, p in self.edges}

    @cached_property
    def roots(self) -> list[str]:
        return sorted((p for p in self.down if p not in self.up), key=title_key)

    @cached_property
    def cycles(self) -> list[list[str]]:
        return find_cycles(self.edges)

    def below_of(self, path: str) -> set[str]:
        """Every note below `path`, at any depth, without `path` itself."""
        seen: set[str] = set()
        stack = [path]
        while stack:
            for c, _ in self.down.get(stack.pop(), ()):
                if c not in seen:
                    seen.add(c)
                    stack.append(c)
        seen.discard(path)
        return seen

    def size(self, path: str) -> int:
        return len(self.below_of(path))

    def depth(self, path: str) -> int:
        """The longest path down from `path`, in edges, up to MAX_DEPTH, never repeating a note."""

        def walk(n: str, seen: frozenset[str]) -> int:
            if len(seen) > MAX_DEPTH:
                return 0
            return max((1 + walk(c, seen | {c}) for c, _ in self.down.get(n, ()) if c not in seen), default=0)

        return walk(path, frozenset([path]))

    def edges_below(self, path: str) -> list[tuple[str, str, str]]:
        """The edges among the notes below `path`, and from them to `path`."""
        inside = self.below_of(path)
        return [(c, rel, p) for c, rel, p in self.edges if c in inside and (p in inside or p == path)]

    def relations_in(self, edges: list[tuple[str, str, str]]) -> list[str]:
        used = {rel for _, rel, _ in edges}
        return [r for r in self.relations if r in used]

    def chains(self, path: str) -> list[list[str]]:
        """Every chain of notes from a root down to `path` (root first, `path` last): no note
        twice, at most MAX_DEPTH edges, at most MAX_PATHS chains. A note with no parent is the
        root of its own chain when it has children; a note in no tree has none."""
        found: list[list[str]] = []

        def walk(n: str, chain: list[str]) -> None:
            if len(found) >= MAX_PATHS:
                return
            parents = self.up.get(n, [])
            if not parents:
                if self.down.get(n):
                    found.append(list(reversed(chain)))
                return
            if len(chain) > MAX_DEPTH:
                return
            for p, _ in sorted(parents, key=lambda x: title_key(x[0])):
                if p not in chain:
                    walk(p, [*chain, p])

        walk(path, [path])
        return found

    def default_root(self, roots: set[str]) -> str:
        """The largest tree, then A–Z."""
        return min(roots, key=lambda r: (-self.size(r), *title_key(r)))


def build_forest(rows: Rows, relations: list[str]) -> Forest:
    """The forest from `hierarchy/edges` rows; relations given as the vault writes them."""
    order = {r: i for i, r in enumerate(relations)}
    best: dict[tuple[str, str], str] = {}
    mtime: dict[str, datetime | None] = {}
    for r in rows:
        rel = relation_name(r["relation"])
        key = (r["child"], r["parent"])
        if key not in best or order.get(rel, len(order)) < order.get(best[key], len(order)):
            best[key] = rel
        mtime[r["child"]] = native(r.get("child_mtime"))
        mtime[r["parent"]] = native(r.get("parent_mtime"))
    edges = sorted(((c, rel, p) for (c, p), rel in best.items()), key=lambda e: (e[2], e[0]))
    return Forest(relations=list(relations), edges=edges, mtime=mtime)


def find_cycles(edges: list[tuple[str, str, str]], limit: int = 100) -> list[list[str]]:
    """Simple cycles along child -> parent edges, each starting at its smallest path."""
    up: dict[str, set[str]] = defaultdict(set)
    for c, _, p in edges:
        up[c].add(p)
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


# --- Index -----------------------------------------------------------------------


def tree_rows(forest: Forest) -> list[TreeRow]:
    rows = []
    for root in forest.roots:
        below = forest.below_of(root)
        times = [t for t in (forest.mtime.get(n) for n in [root, *below]) if t is not None]
        rows.append(TreeRow(
            root=root,
            relations=forest.relations_in(forest.edges_below(root)),
            size=len(below),
            depth=forest.depth(root),
            changed=max(times, default=None),
        ))
    return sorted(rows, key=lambda r: (-r.size, *title_key(r.root)))


def index_of(forest: Forest) -> HierarchyIndex:
    return HierarchyIndex(relations=forest.relations, cycles=forest.cycles, trees=tree_rows(forest))


# --- Focus -----------------------------------------------------------------------


def siblings_of(forest: Forest, child: str, parent: str) -> list[Sibling]:
    return [Sibling(path=c, relation=rel) for c, rel in forest.down.get(parent, []) if c != child]


def tree_path(forest: Forest, chain: list[str]) -> TreePath:
    root, note = chain[0], chain[-1]
    depth = forest.depth(root)
    ancestors = [
        Ancestor(
            path=n,
            level=i,
            relation=forest.relation_of[(n, chain[i - 1])] if i else None,
            siblings=siblings_of(forest, n, chain[i - 1]) if i else [],
        )
        for i, n in enumerate(chain[:-1])
    ]
    parent = chain[-2] if len(chain) > 1 else None
    return TreePath(
        root=root,
        level=len(chain) - 1,
        tree_size=forest.size(root),
        tree_depth=depth,
        ancestors=ancestors,
        note_relation=forest.relation_of[(note, parent)] if parent else None,
        siblings=siblings_of(forest, note, parent) if parent else [],
    )


def below_tree(forest: Forest, path: str, down: int | None) -> list[Below]:
    """The notes below `path`, `down` levels deep (None: up to MAX_DEPTH). A note reached
    through two parents shows under each; a note that would repeat one above it is left out."""
    limit = MAX_DEPTH if down is None else min(down, MAX_DEPTH)

    def walk(n: str, level: int, stack: frozenset[str]) -> list[Below]:
        out = []
        for c, rel in forest.down.get(n, []):
            if c in stack:
                continue
            inner = stack | {c}
            has_more = any(k not in inner for k, _ in forest.down.get(c, []))
            deeper = level < limit
            out.append(Below(
                path=c, relation=rel, level=level, size=forest.size(c),
                truncated=has_more and not deeper,
                children=walk(c, level + 1, inner) if deeper else [],
            ))
        return out

    return walk(path, 1, frozenset([path]))


def focus(forest: Forest, path: str, root: str | None = None, down: int | None = 2) -> HierarchyFocus:
    chains = forest.chains(path)
    selected: int | None = None
    paths: list[TreePath] = []
    if chains:
        default = forest.default_root({c[0] for c in chains})
        chains.sort(key=lambda c: (c[0] != default, *title_key(c[0]), [title_key(n) for n in c]))
        paths = [tree_path(forest, c) for c in chains]
        selected = next((i for i, p in enumerate(paths) if p.root == root), 0)
    counts: dict[str, int] = defaultdict(int)
    for _, rel, _ in forest.edges_below(path):
        counts[rel] += 1
    return HierarchyFocus(
        path=path,
        paths=paths,
        selected=selected,
        size=forest.size(path),
        relations_below={r: counts[r] for r in forest.relations if counts.get(r)},
        below=below_tree(forest, path, down),
        cycles=[c for c in forest.cycles if path in c],
    )


# --- Search ----------------------------------------------------------------------


def hit_of(forest: Forest, row: dict) -> HierarchyHit:
    chains = forest.chains(row["path"])
    roots = {c[0] for c in chains}
    root = forest.default_root(roots) if roots else None
    level = min((len(c) - 1 for c in chains if c[0] == root), default=None)
    return HierarchyHit(
        **ref_of(row).model_dump(), trees=len(roots), is_root=row["path"] in forest.roots,
        size=forest.size(row["path"]), root=root, level=level,
    )


def rank_hits(forest: Forest, rows: Rows, query: str, limit: int) -> list[HierarchyHit]:
    """Notes whose title or an alias holds every word of `query`: an exact title or alias
    first, then notes in a tree, then the rest; within each, the best match, then the most
    linked-to."""
    if not words(query):
        return []
    q = plain(query)
    ranked = []
    for r in rows:
        rank = find_rank(query, r["title"], r["aliases"] or [])
        if rank is None:
            continue
        exact = q in {plain(n) for n in [r["title"], *(r["aliases"] or [])]}
        in_tree = bool(forest.up.get(r["path"]) or forest.down.get(r["path"]))
        ranked.append(((not exact, not in_tree, rank, -r["in_links"], plain(r["title"])), r))
    ranked.sort(key=lambda x: x[0])
    return [hit_of(forest, r) for _, r in ranked[:limit]]


# --- Collection ------------------------------------------------------------------


def forest(client: GraphClient, settings: Settings) -> Forest:
    relations = settings.relations.hierarchy
    types = [r.upper().replace("-", "_") for r in relations]
    return build_forest(client.run_named("hierarchy/edges", types=types), relations)


def hierarchy_index(client: GraphClient, settings: Settings) -> HierarchyIndex:
    """One row per tree (its root, the relations in it, its size and depth, when a note in it
    last changed), largest first, and the cycles."""
    return index_of(forest(client, settings))


def hierarchy_focus(
    client: GraphClient, settings: Settings, path: str, root: str | None = None, down: int | None = 2,
) -> HierarchyFocus | None:
    """Where one note sits: its paths from each root, the one to `root` selected (else the
    largest tree), and the notes below it, `down` levels deep (None: every level). None when
    no note has this path."""
    if not client.run_named("hierarchy/note", path=path):
        return None
    return focus(forest(client, settings), path, root, down)


def hierarchy_search(client: GraphClient, settings: Settings, query: str, limit: int = 8) -> list[HierarchyHit]:
    """Notes by title or alias, with or without accents, each with the trees that hold it."""
    if not words(query):
        return []
    return rank_hits(forest(client, settings), client.run_named("find/notes"), query, limit)
