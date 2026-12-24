"""One note's place among the topics, and the topics it connects: the note page's Topic panel
as data, for the MCP server.

It only puts together what other features compute: the place and the link counts of
`linked_notes`, the topic's row of `topic_map.topic_table`, and the note's row of
`bridge_notes`, so every number equals the one shown there.
"""

from __future__ import annotations

from pydantic import BaseModel

from vaultgraph.features.bridge_notes import BridgeNote, Kind, cached_bridge_notes
from vaultgraph.features.linked_notes import Bridge, NoteTopic, TopicPlace, linked_notes
from vaultgraph.features.topic_clusters import Topic, cached_topic_clusters
from vaultgraph.features.topic_map import TopicRow, topic_table, topics_by_note
from vaultgraph.runtime import Runtime


class SubtopicRef(BaseModel):
    key: str
    label: str
    size: int


class NoteBridge(BaseModel):
    """The note's row of Bridge notes."""

    rank: int  # among every bridge note
    kind: Kind
    paths: float
    spread: float
    connects: list[Bridge]  # most linked notes first


class NoteTopicInfo(BaseModel):
    note: str
    topic: TopicRow | None = None  # None, as all below, when the note is in no topic
    subtopic: SubtopicRef | None = None  # None also when the topic isn't split, or the note is in none of its subtopics
    links_inside: int | None = None  # linked notes in the same topic
    links_outside: int | None = None
    bridge: NoteBridge | None = None  # None also when the note links into no other topic


def connections(row: BridgeNote) -> list[Bridge]:
    """The other topics a bridge note links into, with the paths of its linked notes there."""
    return [Bridge(topic=TopicPlace(key=c.topic.key, label=c.topic.label), notes=[n.path for n in c.notes]) for c in row.connects]


def build_note_topic(path: str, place: NoteTopic | None, topic: Topic | None, table: list[TopicRow],
                     bridges: list[BridgeNote]) -> NoteTopicInfo:
    if place is None or topic is None:
        return NoteTopicInfo(note=path)
    sub = next((s for s in topic.subtopics if place.subtopic and s.key == place.subtopic.key), None)
    row = next((b for b in bridges if b.path == path), None)
    return NoteTopicInfo(
        note=path,
        topic=next(t for t in table if t.key == topic.key),
        subtopic=SubtopicRef(key=sub.key, label=sub.label, size=sub.size) if sub else None,
        links_inside=place.links_inside, links_outside=place.links_outside,
        bridge=NoteBridge(rank=row.rank, kind=row.kind, paths=row.paths, spread=row.spread, connects=connections(row)) if row else None,
    )


def note_topic(rt: Runtime, path: str) -> NoteTopicInfo | None:
    """The topic a note is in and those it connects; None when there is no such note. Raises
    NoTopics when the topics can't be computed."""
    table = topic_table(rt)
    linked = linked_notes(rt, path)
    if linked is None:
        return None
    return build_note_topic(path, linked.topic, topics_by_note(cached_topic_clusters(rt)).get(path), table.topics,
                            cached_bridge_notes(rt).rows)
