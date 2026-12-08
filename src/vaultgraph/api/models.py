"""Response models of the API, and so of its OpenAPI schema and the web app's types.

They validate the rows the feature functions return today (plain dicts); see the
"Typed records" open question in specs/04-web-ui/spec.md. The note and search
records are already Pydantic models and are reused as they are.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel

from vaultgraph.edges import EdgeRow
from vaultgraph.models.lexical import ChunkHit
from vaultgraph.notes import EdgeGroup, EdgeNote, GraphEdge, GraphNode, Neighbourhood, NoteDetail, NoteRef, NoteRow
from vaultgraph.paths import NotePath, PathExplanation, PathStep, StepEdge
from vaultgraph.suggestions.missing_links import (
    ChunkPair, ChunkText, LinkEdge, LinkedToBoth, MissingLink, MissingLinkEval, PairDetail, RecallAtK, RelationRecall,
    SimilarNote,
)

__all__ = [
    "ChunkHit", "EdgeGroup", "EdgeRow", "EdgeNote", "GraphEdge", "GraphNode", "MissingLink", "MissingLinkEval",
    "Neighbourhood", "NoteDetail", "NoteRef", "NoteRow", "RecallAtK", "RelationRecall", "SimilarNote",
    "ChunkPair", "ChunkText", "LinkEdge", "LinkedToBoth", "PairDetail",
    "NotePath", "PathExplanation", "PathStep", "StepEdge",
]


class Root(BaseModel):
    api: str
    docs: str
    web: str | None


class Health(BaseModel):
    neo4j: bool
    neo4j_uri: str
    error: str | None = None  # why Neo4j is unavailable
    gds: bool | None = None
    vault: str
    vault_name: str  # for obsidian://open?vault=
    last_synced_at: datetime | None = None
    notes: int | None = None
    chunks: int | None = None
    vector_index: bool | None = None
    embedder_loaded: bool = False


# --- Graph health ---------------------------------------------------------------


class LabelCount(BaseModel):
    label: str
    notes: int


class SubtypeCount(BaseModel):
    label: str
    subtype: str
    notes: int


class EdgeCount(BaseModel):
    type: str
    edges: int
    link_count: int


class Check(BaseModel):
    name: str
    title: str
    passed: bool
    rows: list[dict[str, Any]]  # each check has its own columns


class DuplicateTitle(BaseModel):
    title_key: str
    paths: list[str]


class GraphHealth(BaseModel):
    last_synced_at: datetime | None
    notes: int
    empty_notes: int
    edges: int
    unresolved_targets: int
    by_label: list[LabelCount]
    by_subtype: list[SubtypeCount]
    edges_by_type: list[EdgeCount]
    checks: list[Check]
    duplicate_titles: list[DuplicateTitle]


# --- Knowledge -------------------------------------------------------------------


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
