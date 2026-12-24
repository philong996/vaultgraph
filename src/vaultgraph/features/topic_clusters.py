"""Topic clusters: the groups the links between notes form, found with Leiden.

Computed when read, on a temporary in-memory GDS graph that is always dropped, and
cached in the `Runtime` until a sync or an embed changes the graph stamp. Nothing is
written to the database.

Two linked notes are one connection, however many edges join them, and a typed relation
makes it a stronger one (`topics.typed_weight`). A topic has no id that outlives a sync:
it is addressed by any note in it, and `key` is its most linked note.

`topics.layers` sets the layers: the first groups the whole graph, each next one splits the
topics above it, each on its own, so a subtopic is always inside its topic.
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from pydantic import BaseModel

from vaultgraph.config import Settings, TopicLayer
from vaultgraph.features.common import GDS_MISSING, NoteRef, Rows, drop_gds_graph, gds_available
from vaultgraph.features.missing_links import graph_stamp
from vaultgraph.graph.client import GraphClient, load_query
from vaultgraph.runtime import Runtime
from vaultgraph.text import relation_type

NAMING_LABELS = ("Evergreen", "Reference")  # the types that name a topic

Pairs = list[tuple[str, str]]  # the two paths of each linked pair
Group = Callable[[list[str], float], dict[str, int]]  # the group of each of these notes, at this gamma


class TopicNote(NoteRef):
    links: int  # notes of the same topic it is linked with


class Topic(BaseModel):
    key: str  # path of its most linked note
    label: str  # title of its most linked Evergreen or Reference note, else of its most linked note
    label_type: str | None  # type of the note it is named after
    size: int
    by_label: dict[str, int]  # notes per type
    links_inside: int  # linked pairs with both notes in the topic
    links_outside: int  # linked pairs with one note in it
    notes: list[TopicNote]  # most linked first
    subtopics: list[Topic] = []  # largest first; empty when the topic isn't split
    no_subtopic: int = 0  # notes of a split topic that are in none of its subtopics


class TopicClusters(BaseModel):
    topics: list[Topic] = []  # largest first
    in_topics: int = 0  # notes in a topic
    in_small_groups: int = 0  # notes in a group below topics.min_size
    small_groups: int = 0
    no_links: int = 0  # notes linked with no other note
    error: str | None = None  # set when the topics couldn't be computed, e.g. GDS is missing


class NoTopics(LookupError):
    """The topics couldn't be computed: `TopicClusters.error`, for a caller that can't show it."""


def naming_note(ranked: list[str], by_path: dict[str, dict]) -> dict:
    """The note a topic is named after: its most linked Evergreen or Reference note, else its
    most linked note. Those two are named after an idea or a thing, where a lecture or a book
    with many links is named after a source."""
    return by_path[next((p for p in ranked if by_path[p]["label"] in NAMING_LABELS), ranked[0])]


def topics_of(communities: dict[str, int], by_path: dict[str, dict], pairs: Pairs, min_size: int) -> list[Topic]:
    """The groups of at least `min_size` notes as topics, largest first. The groups can cover
    only part of the notes: a pair with one note among them counts as a link outside."""
    groups: dict[int, list[str]] = defaultdict(list)
    for path, community in communities.items():
        groups[community].append(path)

    links: Counter[str] = Counter()  # per note, inside its group
    inside: Counter[int] = Counter()
    outside: Counter[int] = Counter()
    for a, b in pairs:
        ca, cb = communities.get(a), communities.get(b)
        if ca == cb and ca is not None:
            links.update((a, b))
            inside[ca] += 1
        else:
            outside.update(c for c in (ca, cb) if c is not None)

    topics = []
    for community, paths in groups.items():
        if len(paths) < min_size:
            continue
        ranked = sorted(paths, key=lambda p: (-links[p], p))
        named = naming_note(ranked, by_path)
        topics.append(Topic(
            key=ranked[0], label=named["title"], label_type=named["label"], size=len(ranked),
            by_label=dict(Counter(by_path[p]["label"] for p in ranked if by_path[p]["label"])),
            links_inside=inside[community], links_outside=outside[community],
            notes=[TopicNote(path=p, title=by_path[p]["title"], label=by_path[p]["label"], subtype=by_path[p]["subtype"], links=links[p])
                   for p in ranked],
        ))
    return sorted(topics, key=lambda t: (-t.size, t.key))


def add_subtopics(topics: list[Topic], layers: list[TopicLayer], group: Group, by_path: dict[str, dict],
                  pairs: Pairs, min_size: int) -> None:
    """Splits each large enough topic with the first of `layers`, then its subtopics with the
    rest. A topic that gives fewer than two subtopics stays whole."""
    if not layers:
        return
    layer, *below = layers
    for topic in topics:
        if topic.size <= layer.split_above:
            continue
        subtopics = topics_of(group([n.path for n in topic.notes], layer.gamma), by_path, pairs, min_size)
        if len(subtopics) < 2:
            continue
        add_subtopics(subtopics, below, group, by_path, pairs, min_size)
        topic.subtopics = subtopics
        topic.no_subtopic = topic.size - sum(t.size for t in subtopics)


def build_topics(communities: dict[str, int], notes: Rows, pairs: Pairs, min_size: int,
                 layers: list[TopicLayer] | None = None, group: Group | None = None) -> TopicClusters:
    """Topics from each linked note's group, every note's `{path, title, label,
    subtype}`, and the linked pairs. Every note is counted once: in a topic, in a small
    group, or without links. `layers` are those below the first, split with `group`."""
    by_path = {n["path"]: n for n in notes}
    topics = topics_of(communities, by_path, pairs, min_size)
    small = [size for size in Counter(communities.values()).values() if size < min_size]
    if layers and group:
        add_subtopics(topics, layers, group, by_path, pairs, min_size)
    return TopicClusters(
        topics=topics, in_topics=sum(t.size for t in topics), in_small_groups=sum(small),
        small_groups=len(small), no_links=len(by_path) - len(communities),
    )


@contextmanager
def links_graph(client: GraphClient, settings: Settings, paths: list[str] | None = None) -> Iterator[str]:
    """The name of a temporary GDS graph of the linked pairs, of every note or of `paths`; dropped at the end."""
    graph = f"vaultgraph-topics-{uuid.uuid4().hex[:12]}"
    try:
        client.run_cypher(load_query("topic_clusters/project"), graph=graph, typed_weight=settings.topics.typed_weight,
                          typed=[relation_type(r) for r in settings.relations.vocabulary], paths=paths)
        yield graph
    finally:
        drop_gds_graph(client, graph)


def communities_of(client: GraphClient, settings: Settings, gamma: float, paths: list[str] | None = None) -> dict[str, int]:
    """Each linked note's group, from Leiden on a temporary GDS graph: of every note, or of
    `paths` and the links between them."""
    with links_graph(client, settings, paths) as graph:
        rows = client.run_cypher(load_query("topic_clusters/leiden"), graph=graph, gamma=gamma, seed=settings.topics.seed)
    return {r["path"]: r["community"] for r in rows}


def topic_clusters(client: GraphClient, settings: Settings) -> TopicClusters:
    if not gds_available(client):
        return TopicClusters(error=GDS_MISSING)
    cfg = settings.topics
    pairs = [(r["a"], r["b"]) for r in client.run_named("topic_clusters/pairs")]
    # GDS can't run on a graph with no relationships.
    communities = communities_of(client, settings, cfg.layers[0].gamma) if pairs else {}
    return build_topics(
        communities, client.run_named("topic_clusters/notes"), pairs, cfg.min_size,
        cfg.layers[1:], lambda paths, gamma: communities_of(client, settings, gamma, paths),
    )


def cached_topic_clusters(rt: Runtime) -> TopicClusters:
    return rt.cached("topic_clusters", graph_stamp(rt.client), lambda: topic_clusters(rt.client, rt.settings))
