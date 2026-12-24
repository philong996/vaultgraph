"""Topic map: how the topics of `topic_clusters` link to each other.

Two topics are joined by an edge when notes of one link to notes of the other. Its weight
is the number of note pairs, each counted once whatever edges join the two notes: the same
pairs Topic clusters counts, so a topic's edges add up to its links outside (less the links
to notes in small groups, which are in no topic).

Wherever kinds of edge meet, a typed relation comes first, then a frontmatter edge, then a
plain link: it says how two notes relate, a link only that they do. It doesn't change the weight.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Collection

from pydantic import BaseModel

from vaultgraph.features.common import NoteRef, Rows
from vaultgraph.features.edges import Kind, frontmatter_fields, kind_of
from vaultgraph.features.missing_links import graph_stamp
from vaultgraph.features.topic_clusters import NoTopics, Topic, TopicClusters, cached_topic_clusters
from vaultgraph.runtime import Runtime
from vaultgraph.text import relation_name

KIND_ORDER: tuple[Kind, ...] = ("relation", "frontmatter", "link")
MAX_TOP_NOTES = 5
MAX_SUBTOPIC_PAIRS = 3
NO_SUBTOPIC = "In no subtopic"

NotePairs = dict[tuple[str, str], Rows]  # the edges joining two notes, by their paths in order


class NotFound(LookupError):
    """The two notes given are not in two linked topics."""


class NotInTopic(LookupError):
    """The note given to name a topic is in none."""


class MapSubtopic(BaseModel):
    key: str
    label: str
    label_type: str | None
    size: int
    by_label: dict[str, int]  # notes per type
    links_inside: int


class MapTopic(MapSubtopic):
    links_outside: int
    subtopics: list[MapSubtopic] = []


class KindCounts(BaseModel):
    relation: int = 0
    frontmatter: int = 0
    link: int = 0


class TopicEdge(BaseModel):
    a: str  # topic keys, a before b
    b: str
    pairs: int  # linked note pairs: the weight
    relationships: int  # every edge between those notes, of every kind
    by_kind: KindCounts
    normalized: float  # pairs / sqrt(size of a * size of b)


class TopicMapSummary(BaseModel):
    topics: int = 0
    linked_pairs: int = 0
    possible_pairs: int = 0
    standing_alone: int = 0  # topics with no edge


class TopicMap(BaseModel):
    topics: list[MapTopic] = []  # largest first
    edges: list[TopicEdge] = []  # strongest first
    summary: TopicMapSummary = TopicMapSummary()
    error: str | None = None  # set when the topics couldn't be computed, e.g. GDS is missing


class TopicPair(BaseModel):
    """Two linked notes, in the direction of their strongest kind of edge."""

    source: NoteRef
    target: NoteRef
    kind: Kind  # the strongest kind joining them
    relations: list[str] = []  # typed relations and frontmatter edges, as the vault writes them
    both_ways: bool = False


class TopicEdgeNote(NoteRef):
    count: int  # pairs of the edge it is in


class SubtopicEnd(BaseModel):
    key: str | None  # None for notes in no subtopic
    label: str  # then the topic's own name, when the topic isn't split


class SubtopicPair(BaseModel):
    a: SubtopicEnd  # in the edge's topic a
    b: SubtopicEnd
    count: int


class TopicEdgeDetail(BaseModel):
    edge: TopicEdge
    pairs: list[TopicPair]  # typed relations first
    top_notes: list[TopicEdgeNote]  # the notes in most pairs
    subtopic_pairs: list[SubtopicPair]


class NoteCounts(BaseModel):
    """Every note of the vault, each counted once."""

    in_topics: int
    in_small_groups: int  # in a group below topics.min_size
    no_links: int


class TopicRow(BaseModel):
    """A topic as a row of the table on Topic clusters: counts, no lists."""

    key: str
    label: str
    size: int
    subtopics: int
    by_label: dict[str, int]  # notes per type
    links_inside: int
    links_outside: int
    linked_topics: int  # other topics it has an edge to


class TopicTable(BaseModel):
    notes: NoteCounts
    topics: list[TopicRow]  # largest first


# --- Pure helpers ----------------------------------------------------------------


def topics_by_note(clusters: TopicClusters) -> dict[str, Topic]:
    return {n.path: t for t in clusters.topics for n in t.notes}


def topic_of(clusters: TopicClusters, path: str, min_size: int) -> Topic:
    """The first-layer topic holding this note, which can be any note of it."""
    topic = topics_by_note(clusters).get(path)
    if topic is None:
        raise NotInTopic(f"{path} is in no topic: it links to no note, or only to a group of fewer than {min_size} notes")
    return topic


def build_topic_table(clusters: TopicClusters, found: TopicMap) -> TopicTable:
    linked = Counter(k for e in found.edges for k in (e.a, e.b))
    return TopicTable(
        notes=NoteCounts(in_topics=clusters.in_topics, in_small_groups=clusters.in_small_groups, no_links=clusters.no_links),
        topics=[
            TopicRow(key=t.key, label=t.label, size=t.size, subtopics=len(t.subtopics), by_label=t.by_label,
                     links_inside=t.links_inside, links_outside=t.links_outside, linked_topics=linked[t.key])
            for t in clusters.topics
        ],
    )


def note_pairs(clusters: TopicClusters, rows: Rows) -> dict[tuple[str, str], NotePairs]:
    """The note pairs between each two topics, by the topics' keys in order. Links to a note
    in no topic are left out."""
    topic = topics_by_note(clusters)
    found: dict[tuple[str, str], NotePairs] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        a, b = topic.get(r["source"]), topic.get(r["target"])
        if a is None or b is None or a.key == b.key:
            continue
        x, y = sorted((a.key, b.key))
        s, t = sorted((r["source"], r["target"]))
        found[x, y][s, t].append(r)
    return found


def topic_edge(a: Topic, b: Topic, pairs: NotePairs, frontmatter_types: Collection[str]) -> TopicEdge:
    kinds = Counter(kind_of(r["type"], set(frontmatter_types)) for edges in pairs.values() for r in edges)
    return TopicEdge(
        a=a.key, b=b.key, pairs=len(pairs), relationships=sum(kinds.values()), by_kind=KindCounts(**kinds),
        normalized=round(len(pairs) / math.sqrt(a.size * b.size), 2),
    )


def topic_map(clusters: TopicClusters, rows: Rows, frontmatter_types: Collection[str]) -> TopicMap:
    """The topics and their edges. `rows` are every edge between two notes: `{source, target, type}`."""
    if clusters.error:
        return TopicMap(error=clusters.error)
    by_key = {t.key: t for t in clusters.topics}
    edges = [topic_edge(by_key[a], by_key[b], pairs, frontmatter_types) for (a, b), pairs in note_pairs(clusters, rows).items()]
    edges.sort(key=lambda e: (-e.pairs, -e.by_kind.relation, e.a, e.b))
    linked = {k for e in edges for k in (e.a, e.b)}
    n = len(by_key)
    return TopicMap(
        topics=[
            MapTopic(**t.model_dump(include=set(MapTopic.model_fields) - {"subtopics"}),
                     subtopics=[MapSubtopic(**s.model_dump(include=set(MapSubtopic.model_fields))) for s in t.subtopics])
            for t in clusters.topics
        ],
        edges=edges,
        summary=TopicMapSummary(topics=n, linked_pairs=len(edges), possible_pairs=n * (n - 1) // 2, standing_alone=n - len(linked)),
    )


def topic_pair(edges: Rows, notes: dict[str, NoteRef], frontmatter_types: Collection[str]) -> TopicPair:
    """One row for two notes, however many edges join them."""
    def rank(r: dict) -> int:
        return KIND_ORDER.index(kind_of(r["type"], set(frontmatter_types)))

    ranked = sorted(edges, key=lambda r: (rank(r), r["type"], r["source"]))
    first = ranked[0]
    return TopicPair(
        source=notes[first["source"]], target=notes[first["target"]], kind=KIND_ORDER[rank(first)],
        relations=list(dict.fromkeys(relation_name(r["type"]) for r in ranked if KIND_ORDER[rank(r)] != "link")),
        both_ways=len({r["source"] for r in edges}) == 2,
    )


def subtopic_end(topic: Topic, path: str) -> tuple[str | None, str]:
    for s in topic.subtopics:
        if any(n.path == path for n in s.notes):
            return s.key, s.label
    return None, NO_SUBTOPIC if topic.subtopics else topic.label


def topic_edge_detail(clusters: TopicClusters, rows: Rows, frontmatter_types: Collection[str], a: str, b: str) -> TopicEdgeDetail:
    """What joins the topics holding notes `a` and `b`, in either order."""
    topic = topics_by_note(clusters)
    for path in (a, b):
        if path not in topic:
            raise NotFound(f"not in a topic: {path}")
    if topic[a].key == topic[b].key:
        raise NotFound(f"in the same topic: {a} and {b}")
    ta, tb = sorted((topic[a], topic[b]), key=lambda t: t.key)
    found = note_pairs(clusters, rows).get((ta.key, tb.key))
    if not found:
        raise NotFound(f"no links between the topics {ta.label} and {tb.label}")

    notes = {n.path: NoteRef(path=n.path, title=n.title, label=n.label, subtype=n.subtype) for t in (ta, tb) for n in t.notes}
    pairs: list[TopicPair] = []
    in_pairs: Counter[str] = Counter()  # per note: pairs, and those with a typed relation
    in_typed: Counter[str] = Counter()
    between: Counter[tuple] = Counter()  # the same per two subtopics
    between_typed: Counter[tuple] = Counter()
    for paths, edges in found.items():
        pair = topic_pair(edges, notes, frontmatter_types)
        pairs.append(pair)
        x, y = paths if topic[paths[0]].key == ta.key else paths[::-1]
        ends = (subtopic_end(ta, x), subtopic_end(tb, y))
        in_pairs.update(paths)
        between[ends] += 1
        if pair.kind == "relation":
            in_typed.update(paths)
            between_typed[ends] += 1

    pairs.sort(key=lambda p: (KIND_ORDER.index(p.kind), p.source.title, p.target.title, p.source.path, p.target.path))
    top_notes = sorted(in_pairs, key=lambda p: (-in_pairs[p], -in_typed[p], p))[:MAX_TOP_NOTES]
    top = sorted(between, key=lambda e: (-between[e], -between_typed[e], [(k or "", label) for k, label in e]))[:MAX_SUBTOPIC_PAIRS]
    return TopicEdgeDetail(
        edge=topic_edge(ta, tb, found, frontmatter_types),
        pairs=pairs,
        top_notes=[TopicEdgeNote(**notes[p].model_dump(), count=in_pairs[p]) for p in top_notes],
        subtopic_pairs=[
            SubtopicPair(a=SubtopicEnd(key=x[0], label=x[1]), b=SubtopicEnd(key=y[0], label=y[1]), count=between[x, y]) for x, y in top
        ],
    )


# --- Feature functions -------------------------------------------------------------


def _links(rt: Runtime) -> Rows:
    return rt.cached("topic_map_links", graph_stamp(rt.client), lambda: rt.client.run_named("topic_map/links"))


def cached_topic_map(rt: Runtime) -> TopicMap:
    def compute() -> TopicMap:
        clusters = cached_topic_clusters(rt)
        return topic_map(clusters, [] if clusters.error else _links(rt), frontmatter_fields(rt.settings))

    return rt.cached("topic_map", graph_stamp(rt.client), compute)


def topic_table(rt: Runtime) -> TopicTable:
    """The topics as a table of counts, from the cached topics and map. Raises NoTopics when
    they can't be computed."""
    clusters = cached_topic_clusters(rt)
    if clusters.error:
        raise NoTopics(clusters.error)
    return build_topic_table(clusters, cached_topic_map(rt))


def explain_topic_edge(rt: Runtime, a: str, b: str) -> TopicEdgeDetail:
    """What joins the topics holding notes `a` and `b`, from the same cached topics and links as the map."""
    clusters = cached_topic_clusters(rt)
    if clusters.error:
        raise NotFound(clusters.error)
    return topic_edge_detail(clusters, _links(rt), frontmatter_fields(rt.settings), a, b)
