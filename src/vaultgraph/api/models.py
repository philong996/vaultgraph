"""Response models of the API, and so of its OpenAPI schema and the web app's types.

Most are the feature functions' own records, re-exported here so the routes and the
OpenAPI schema find them in one place.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from vaultgraph.edges import EdgeRow
from vaultgraph.models.lexical import ChunkHit
from vaultgraph.notes import (
    Compass, CompassRow, CompassSide, EdgeGroup, EdgeNote, GraphEdge, GraphNode, Neighbourhood, NoteDetail, NoteRef, NoteRow,
)
from vaultgraph.reports.graph_health import Check, DuplicateTitle, EdgeCount, GraphHealth, LabelCount, SubtypeCount
from vaultgraph.reports.knowledge import (
    Hierarchy, HierarchyEdge, HubRow, Hubs, MostWantedRow, OpenQuestionRow, OrphanRow,
    ReadingGapRow, Rule, RuleRow, SeveralParents, TreeNode,
)
from vaultgraph.paths import NotePath, PathExplanation, PathStep, StepEdge
from vaultgraph.suggestions.blocks import Block, BlockMatch, BlocksEval, NoteBlocks, ScoreSpread
from vaultgraph.suggestions.missing_links import (
    ChunkPair, ChunkText, LinkEdge, LinkedToBoth, MissingLink, MissingLinkEval, PairDetail, RecallAtK, RelationRecall,
    SimilarNote,
)

__all__ = [
    "ChunkHit", "Compass", "CompassRow", "CompassSide", "EdgeGroup", "EdgeRow", "EdgeNote", "GraphEdge", "GraphNode", "MissingLink", "MissingLinkEval",
    "Neighbourhood", "NoteDetail", "NoteRef", "NoteRow", "RecallAtK", "RelationRecall", "SimilarNote",
    "ChunkPair", "ChunkText", "LinkEdge", "LinkedToBoth", "PairDetail",
    "NotePath", "PathExplanation", "PathStep", "StepEdge",
    "Check", "DuplicateTitle", "EdgeCount", "GraphHealth", "LabelCount", "SubtypeCount",
    "Hierarchy", "HierarchyEdge", "HubRow", "Hubs", "MostWantedRow", "OpenQuestionRow", "OrphanRow",
    "ReadingGapRow", "Rule", "RuleRow", "SeveralParents", "TreeNode",
    "Block", "BlockMatch", "BlocksEval", "NoteBlocks", "ScoreSpread",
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
