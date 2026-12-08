"""The knowledge features: a summary, and one endpoint per feature."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from vaultgraph.analytics import hubs as hub_ranking
from vaultgraph.api.deps import AppState, client, state
from vaultgraph.api.routes.suggestions import cached_missing_links, has_index
from vaultgraph.api.models import (
    Hierarchy, HierarchyEdge, Hubs, KnowledgeSummary, MostWantedRow, OpenQuestionRow, OrphanRow,
    ReadingGapRow, Rule, SeveralParents, TreeNode,
)
from vaultgraph.graph.client import GraphClient
from vaultgraph.reports import knowledge

router = APIRouter(prefix="/knowledge")


def _tree(node: knowledge.TreeNode) -> TreeNode:
    rel = knowledge.HIERARCHY_RELATIONS.get(node.relation, node.relation) if node.relation else None
    return TreeNode(path=node.path, relation=rel, children=[_tree(c) for c in node.children])


def _contains(node: knowledge.TreeNode, path: str) -> bool:
    return node.path == path or any(_contains(c, path) for c in node.children)


@router.get("/summary", response_model=KnowledgeSummary)
def summary(st: AppState = Depends(state)) -> KnowledgeSummary:
    k = knowledge.collect(st.client, st.settings)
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
        missing_links=len(cached_missing_links(st)) if has_index(st) else None,
    )


@router.get("/most-wanted", response_model=list[MostWantedRow])
def most_wanted(g: GraphClient = Depends(client)):
    return knowledge.most_wanted(g)


@router.get("/orphans", response_model=list[OrphanRow])
def orphans(g: GraphClient = Depends(client)):
    return knowledge.orphans(g)


@router.get("/reading-gap", response_model=list[ReadingGapRow])
def reading_gap(g: GraphClient = Depends(client)):
    return knowledge.reading_gap(g)


@router.get("/open-questions", response_model=list[OpenQuestionRow])
def open_questions(g: GraphClient = Depends(client)):
    return knowledge.open_questions(g)


@router.get("/hubs", response_model=Hubs)
def hubs(limit: int = Query(knowledge.HUB_LIMIT, ge=1, le=200), g: GraphClient = Depends(client)) -> Hubs:
    h = hub_ranking.rank(g, limit=limit)
    return Hubs(rows=h.rows, error=h.error)


@router.get("/hierarchy", response_model=Hierarchy)
def hierarchy(
    path: str | None = Query(None, description="Only the trees that contain this note"),
    g: GraphClient = Depends(client),
) -> Hierarchy:
    h = knowledge.hierarchy(g)
    roots = [r for r in h.roots if path is None or _contains(r, path)]
    return Hierarchy(
        roots=[_tree(r) for r in roots],
        cycles=[c for c in h.cycles if path is None or path in c],
        several_parents=[
            SeveralParents(path=c, parents=ps) for c, ps in h.several_parents.items()
            if path is None or path == c or path in ps
        ],
        edges=[HierarchyEdge(**e) for e in h.edges if path is None or path in (e["child"], e["parent"])],
    )


@router.get("/rules", response_model=list[Rule])
def rules(g: GraphClient = Depends(client)) -> list[Rule]:
    found = knowledge.rule_candidates(g)
    return [
        Rule(rule=rule, title=title, pattern=pattern, relation=relation, rows=found.get(rule, []))
        for rule, (title, pattern, relation) in knowledge.RULES.items()
    ]


