"""Topic clusters: the groups the links between notes form, found with Leiden.

Computed when read, on a temporary in-memory GDS graph that is always dropped, and
cached in the `Runtime` until a sync or an embed changes the graph stamp. Nothing is
written to the database.

Two linked notes are one connection, however many edges join them, and a typed relation
makes it a stronger one (`topics.typed_weight`). A topic has no id that outlives a sync:
it is addressed by any note in it, and `key` is the note it is named after.

It is named after its broadest note, the one with the most of the topic's notes below it in the
hierarchy, when that is at least `topics.name_share` of the topic; otherwise after its most
linked note. So a broad note names its topic with links from only the few concepts under it.

`topics.layers` sets the layers: the first groups the whole graph, each next one splits the
topics above it, each on its own, so a subtopic is always inside its topic.
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Literal

from pydantic import BaseModel

from vaultgraph.config import DEFAULT_NAME_SHARE, Settings, TopicLayer
from vaultgraph.features.common import GDS_MISSING, NoteRef, Rows, drop_gds_graph, gds_available
from vaultgraph.features.hierarchy import forest
from vaultgraph.features.missing_links import graph_stamp
from vaultgraph.graph.client import GraphClient, load_query
from vaultgraph.runtime import Runtime
from vaultgraph.text import relation_type

NAMING_LABELS = ("Evergreen", "Reference")  # the types that name a topic

Pairs = list[tuple[str, str]]  # the two paths of each linked pair
Group = Callable[[list[str], float], dict[str, int]]  # the group of each of these notes, at this gamma
Below = Callable[[str], set[str]]  # every note below this one in the hierarchy, at any depth


class TopicNote(NoteRef):
    links: int  # notes of the same topic it is linked with


class BroadestNote(BaseModel):
    path: str
    title: str
    below: int  # notes of the topic below it in the hierarchy


class TopicNaming(BaseModel):
    """Why a topic has its name."""

    rule: Literal["hierarchy", "links"]
    links: int  # notes of the topic that the note it is named after is linked with
    broadest: BroadestNote | None  # the note with the most below it; None when no note has any
    min_share: float  # of the topic's notes, needed below the broadest one for it to name the topic


class Topic(BaseModel):
    key: str  # path of the note it is named after
    label: str  # title of that note
    label_type: str | None  # type of that note
    naming: TopicNaming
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


def naming_of(ranked: list[str], links: Counter[str], by_path: dict[str, dict], below: Below, min_share: float) -> tuple[str, TopicNaming]:
    """The note a topic is named after and why, from its notes with the most linked first: the Evergreen
    or Reference note with the most of them below it, if that is `min_share` of them, else the
    most linked one, else the most linked note. Those two types are named after an idea or a
    thing, where a lecture or a book with many links is named after a source."""
    members = set(ranked)
    candidates = [p for p in ranked if by_path[p]["label"] in NAMING_LABELS]
    counts = {p: len(below(p) & members) for p in candidates}
    top = max(candidates, key=counts.__getitem__, default=None)  # of equal counts, the most linked
    broadest = BroadestNote(path=top, title=by_path[top]["title"], below=counts[top]) if top and counts[top] else None
    if broadest and broadest.below / len(ranked) >= min_share:
        rule, path = "hierarchy", broadest.path
    else:
        rule, path = "links", (candidates or ranked)[0]
    return path, TopicNaming(rule=rule, links=links[path], broadest=broadest, min_share=min_share)


def topics_of(communities: dict[str, int], by_path: dict[str, dict], pairs: Pairs, min_size: int,
              below: Below, name_share: float) -> list[Topic]:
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
        key, naming = naming_of(ranked, links, by_path, below, name_share)
        named = by_path[key]
        topics.append(Topic(
            key=key, label=named["title"], label_type=named["label"], naming=naming, size=len(ranked),
            by_label=dict(Counter(by_path[p]["label"] for p in ranked if by_path[p]["label"])),
            links_inside=inside[community], links_outside=outside[community],
            notes=[TopicNote(path=p, title=by_path[p]["title"], label=by_path[p]["label"], subtype=by_path[p]["subtype"], links=links[p])
                   for p in ranked],
        ))
    return sorted(topics, key=lambda t: (-t.size, t.key))


def add_subtopics(topics: list[Topic], layers: list[TopicLayer], group: Group, by_path: dict[str, dict],
                  pairs: Pairs, min_size: int, below: Below, name_share: float) -> None:
    """Splits each large enough topic with the first of `layers`, then its subtopics with the
    rest. A topic that gives fewer than two subtopics stays whole."""
    if not layers:
        return
    layer, *deeper = layers
    for topic in topics:
        if topic.size <= layer.split_above:
            continue
        subtopics = topics_of(group([n.path for n in topic.notes], layer.gamma), by_path, pairs, min_size, below, name_share)
        if len(subtopics) < 2:
            continue
        add_subtopics(subtopics, deeper, group, by_path, pairs, min_size, below, name_share)
        topic.subtopics = subtopics
        topic.no_subtopic = topic.size - sum(t.size for t in subtopics)


def build_topics(communities: dict[str, int], notes: Rows, pairs: Pairs, min_size: int,
                 layers: list[TopicLayer] | None = None, group: Group | None = None,
                 below: Below = lambda path: set(), name_share: float = DEFAULT_NAME_SHARE) -> TopicClusters:
    """Topics from each linked note's group, every note's `{path, title, label,
    subtype}`, and the linked pairs. Every note is counted once: in a topic, in a small
    group, or without links. `layers` are those below the first, split with `group`.
    `below` gives the notes under a note in the hierarchy, for the topics' names."""
    by_path = {n["path"]: n for n in notes}
    topics = topics_of(communities, by_path, pairs, min_size, below, name_share)
    small = [size for size in Counter(communities.values()).values() if size < min_size]
    if layers and group:
        add_subtopics(topics, layers, group, by_path, pairs, min_size, below, name_share)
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
        forest(client, settings).below_of, cfg.name_share,
    )


def cached_topic_clusters(rt: Runtime) -> TopicClusters:
    return rt.cached("topic_clusters", graph_stamp(rt.client), lambda: topic_clusters(rt.client, rt.settings))
