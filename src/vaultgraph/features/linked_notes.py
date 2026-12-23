"""One note's linked notes, each once, with the topic each is in and what the links reach.

For the note page's topic panel and its list of linked notes. The topics and the links
between them are the cached ones of `topic_clusters` and `topic_map`, so the totals equal
those on Topic clusters. The rest is pure, so it can be tested without Neo4j.

Two notes joined by several edges are one linked note. A typed relation or a frontmatter
edge says more than the plain link stored beside it, so the plain link then isn't listed.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection
from typing import Any, Literal

from pydantic import BaseModel

from vaultgraph.features.common import NoteRef, Rows, ref_of
from vaultgraph.features.edges import Kind, frontmatter_fields, kind_of
from vaultgraph.features.note import note_row
from vaultgraph.features.topic_clusters import Topic, TopicClusters, cached_topic_clusters
from vaultgraph.features.topic_map import KIND_ORDER, NO_SUBTOPIC, TopicMap, cached_topic_map, topics_by_note
from vaultgraph.models.domain import LINKS_TO
from vaultgraph.runtime import Runtime
from vaultgraph.text import plain, relation_name

MAX_NEARBY = 8


class LinkedRelation(BaseModel):
    name: str  # as the vault writes it: belong-to; "link" for a plain link
    kind: Kind
    direction: Literal["out", "in", "both"]  # out: written in this note; in: in the other one


class TopicPlace(BaseModel):
    key: str
    label: str


class SubtopicPlace(BaseModel):
    key: str | None  # None for a note of a split topic that is in none of its subtopics
    label: str


class NotePlace(BaseModel):
    topic: TopicPlace
    subtopic: SubtopicPlace | None = None  # None when the topic isn't split


class LinkedNote(NoteRef):
    relations: list[LinkedRelation]  # typed relations first
    sections: list[str]  # the headings the links are under; "" is the text before the first
    place: NotePlace | None = None  # None when the note is in no topic


class Bridge(BaseModel):
    """This note's links to one other topic."""

    topic: TopicPlace
    notes: list[str]  # paths of the linked notes in it


class NearbyTopic(BaseModel):
    """A subtopic of the note's topic, or a topic linked with it, that holds no linked note."""

    kind: Literal["subtopic", "topic"]
    key: str
    label: str


class NoteTopic(NotePlace):
    links_inside: int  # linked notes in the same topic
    topic_links_inside: int  # linked pairs in the whole topic
    links_outside: int
    topic_links_outside: int
    bridges: list[Bridge]  # most linked notes first
    nearby: list[NearbyTopic]  # subtopics first


class LinkedNotes(BaseModel):
    path: str
    title: str
    links_to: int  # distinct notes this one links to
    linked_from: int  # distinct notes that link to it
    notes: list[LinkedNote]  # typed relations first, then frontmatter edges, then plain links; by title
    topic: NoteTopic | None = None  # None when the note is in no topic, or there are no topics


def place_of(topic: Topic | None, path: str) -> NotePlace | None:
    if topic is None:
        return None
    subtopic = None
    if topic.subtopics:
        found = next((s for s in topic.subtopics if any(n.path == path for n in s.notes)), None)
        subtopic = SubtopicPlace(key=found.key, label=found.label) if found else SubtopicPlace(key=None, label=NO_SUBTOPIC)
    return NotePlace(topic=TopicPlace(key=topic.key, label=topic.label), subtopic=subtopic)


def linked_note(out_rows: Rows, in_rows: Rows, frontmatter_types: Collection[str], place: NotePlace | None) -> LinkedNote:
    """One row for the note at the other end of these edges, however many there are."""
    ways: dict[str, set[str]] = defaultdict(set)
    for way, rows in (("out", out_rows), ("in", in_rows)):
        for r in rows:
            ways[r["type"]].add(way)
    typed = [t for t in ways if t != LINKS_TO]
    relations = [
        LinkedRelation(
            name="link" if t == LINKS_TO else relation_name(t), kind=kind_of(t, set(frontmatter_types)),
            direction="both" if len(ways[t]) == 2 else next(iter(ways[t])),  # type: ignore[arg-type]
        )
        for t in typed or [LINKS_TO]
    ]
    relations.sort(key=lambda r: (KIND_ORDER.index(r.kind), r.name))
    # Only a plain link stores its headings; a typed relation has one beside it, the same way.
    shown = {way for t in typed or [LINKS_TO] for way in ways[t]}
    sections = [
        s for way, rows in (("out", out_rows), ("in", in_rows)) if way in shown
        for r in rows if r["type"] == LINKS_TO for s in r.get("sections") or []
    ]
    return LinkedNote(**ref_of((out_rows or in_rows)[0]).model_dump(), relations=relations,
                      sections=list(dict.fromkeys(sections)), place=place)


def nearby_topics(topic: Topic, own: NotePlace, notes: list[LinkedNote], links: dict[str, int], labels: dict[str, str]) -> list[NearbyTopic]:
    """The other subtopics of the topic, then the topics linked with it, that hold no linked note.
    `links` are the topic's links with each other topic, by key."""
    reached = {n.place.topic.key for n in notes if n.place}
    inside = {p.subtopic.key for p in [own, *(n.place for n in notes)] if p and p.subtopic and p.topic.key == topic.key}
    subtopics = [NearbyTopic(kind="subtopic", key=s.key, label=s.label) for s in topic.subtopics if s.key not in inside]
    others = sorted((k for k in links if k not in reached), key=lambda k: (-links[k], labels[k]))
    return [*subtopics, *(NearbyTopic(kind="topic", key=k, label=labels[k]) for k in others)][:MAX_NEARBY]


def build_linked_notes(head: dict[str, Any], out_rows: Rows, in_rows: Rows, clusters: TopicClusters, topic_map: TopicMap,
                       frontmatter_types: Collection[str]) -> LinkedNotes:
    """`head` is the note's `path` and `title`; `out_rows` and `in_rows` its edges as `{type, path,
    title, label, subtype, sections}`. A note's links to itself are left out."""
    me = head["path"]
    by_note = topics_by_note(clusters)
    out: dict[str, Rows] = defaultdict(list)
    into: dict[str, Rows] = defaultdict(list)
    for rows, found in ((out_rows, out), (in_rows, into)):
        for r in rows:
            if r["path"] != me:
                found[r["path"]].append(r)

    notes = [linked_note(out.get(p, []), into.get(p, []), frontmatter_types, place_of(by_note.get(p), p)) for p in {**out, **into}]
    notes.sort(key=lambda n: (KIND_ORDER.index(n.relations[0].kind), plain(n.title), n.path))

    result = LinkedNotes(path=me, title=head["title"], links_to=len(out), linked_from=len(into), notes=notes)
    topic = by_note.get(me)
    own = place_of(topic, me)
    if topic is None or own is None:
        return result

    links = {e.b if e.a == topic.key else e.a: e.pairs for e in topic_map.edges if topic.key in (e.a, e.b)}
    reached: dict[str, list[LinkedNote]] = defaultdict(list)
    for n in notes:
        if n.place and n.place.topic.key != topic.key:
            reached[n.place.topic.key].append(n)
    bridges = [Bridge(topic=ns[0].place.topic, notes=[n.path for n in ns]) for ns in reached.values() if ns[0].place]
    inside = sum(1 for n in notes if n.place and n.place.topic.key == topic.key)
    result.topic = NoteTopic(
        topic=own.topic, subtopic=own.subtopic,
        links_inside=inside, topic_links_inside=topic.links_inside,
        links_outside=len(notes) - inside, topic_links_outside=topic.links_outside,
        bridges=sorted(bridges, key=lambda b: (-len(b.notes), b.topic.label)),
        nearby=nearby_topics(topic, own, notes, links, {t.key: t.label for t in clusters.topics}),
    )
    return result


def linked_notes(rt: Runtime, path: str) -> LinkedNotes | None:
    """Each note linked with this one, once, with the topics the links reach."""
    row = note_row(rt.client, path)
    if row is None:
        return None
    return build_linked_notes(
        {"path": row["props"]["path"], "title": row["props"]["title"]}, row["out_edges"], row["in_edges"],
        cached_topic_clusters(rt), cached_topic_map(rt), frontmatter_fields(rt.settings),
    )
