"""Response models of the API, and so of its OpenAPI schema and the web app's types.

Most are the feature functions' own records, re-exported here so the routes and the
OpenAPI schema find them in one place.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from vaultgraph.features.bridge_notes import BridgeNote, BridgeNotes, Connection, Cutoffs, TopicRef
from vaultgraph.features.common import EdgeNote, NoteRef
from vaultgraph.features.compass import Compass, CompassRow, CompassSide
from vaultgraph.features.edges import EdgeRow
from vaultgraph.features.graph_health import Check, DuplicateTitle, EdgeCount, GraphHealth, LabelCount, SubtypeCount
from vaultgraph.features.hierarchy import (
    Ancestor, Below, HierarchyFocus, HierarchyHit, HierarchyIndex, Sibling, TreePath, TreeRow,
)
from vaultgraph.features.hubs import HubRow, Hubs
from vaultgraph.features.inference import Rule, RuleRow
from vaultgraph.features.linked_notes import (
    Bridge, LinkedNote, LinkedNotes, LinkedRelation, NearbyTopic, NotePlace, NoteTopic, SubtopicPlace, TopicPlace,
)
from vaultgraph.features.missing_links import (
    ChunkPair, ChunkText, LinkEdge, LinkedToBoth, MissingLink, MissingLinkEval, PairDetail, RecallAtK, RelationRecall,
    SimilarNote,
)
from vaultgraph.features.most_wanted import MostWantedRow
from vaultgraph.features.neighbourhood import GraphEdge, GraphNode, Neighbourhood
from vaultgraph.features.note import EdgeGroup, NoteDetail, NoteRow
from vaultgraph.features.open_questions import OpenQuestionRow
from vaultgraph.features.orphans import OrphanRow
from vaultgraph.features.reading_gap import Block, BlockMatch, BlocksEval, NoteBlocks, ReadingGapRow, ScoreSpread
from vaultgraph.features.relationship import NotePath, PathExplanation, PathStep, StepEdge
from vaultgraph.features.topic_clusters import Topic, TopicClusters, TopicNote
from vaultgraph.features.topic_map import (
    KindCounts, MapSubtopic, MapTopic, SubtopicEnd, SubtopicPair, TopicEdge, TopicEdgeDetail, TopicEdgeNote, TopicMap,
    TopicMapSummary, TopicPair,
)
from vaultgraph.models.lexical import ChunkHit

__all__ = [
    "ChunkHit", "Compass", "CompassRow", "CompassSide", "EdgeGroup", "EdgeRow", "EdgeNote", "GraphEdge", "GraphNode", "MissingLink", "MissingLinkEval",
    "Neighbourhood", "NoteDetail", "NoteRef", "NoteRow", "RecallAtK", "RelationRecall", "SimilarNote",
    "ChunkPair", "ChunkText", "LinkEdge", "LinkedToBoth", "PairDetail",
    "NotePath", "PathExplanation", "PathStep", "StepEdge",
    "Check", "DuplicateTitle", "EdgeCount", "GraphHealth", "LabelCount", "SubtypeCount",
    "Ancestor", "Below", "HierarchyFocus", "HierarchyHit", "HierarchyIndex", "Sibling", "TreePath", "TreeRow",
    "HubRow", "Hubs", "MostWantedRow", "OpenQuestionRow", "OrphanRow", "ReadingGapRow", "Rule", "RuleRow",
    "Block", "BlockMatch", "BlocksEval", "NoteBlocks", "ScoreSpread",
    "Topic", "TopicClusters", "TopicNote",
    "KindCounts", "MapSubtopic", "MapTopic", "SubtopicEnd", "SubtopicPair", "TopicEdge", "TopicEdgeDetail", "TopicEdgeNote", "TopicMap",
    "TopicMapSummary", "TopicPair",
    "Bridge", "LinkedNote", "LinkedNotes", "LinkedRelation", "NearbyTopic", "NotePlace", "NoteTopic", "SubtopicPlace", "TopicPlace",
    "BridgeNote", "BridgeNotes", "Connection", "Cutoffs", "TopicRef",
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
