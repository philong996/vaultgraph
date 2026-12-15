"""Topic clusters: the groups the links between notes form, found with Leiden.

Computed when read, on a temporary in-memory GDS graph that is always dropped, and
cached in the `Runtime` until a sync or an embed changes the graph stamp. Nothing is
written to the database.

Two linked notes are one connection, however many edges join them, and a typed relation
makes it a stronger one (`topics.typed_weight`). A topic has no id that outlives a sync:
it is addressed by any note in it, and `key` is its most linked note.
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict

from pydantic import BaseModel

from vaultgraph.config import Settings
from vaultgraph.features.common import GDS_MISSING, NoteRef, Rows, drop_gds_graph, gds_available
from vaultgraph.features.missing_links import graph_stamp
from vaultgraph.graph.client import GraphClient, load_query
from vaultgraph.runtime import Runtime
from vaultgraph.text import relation_type

NAMING_LABELS = ("Evergreen", "Reference")  # the types that name a topic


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


class TopicClusters(BaseModel):
    topics: list[Topic] = []  # largest first
    in_topics: int = 0  # notes in a topic
    in_small_groups: int = 0  # notes in a group below topics.min_size
    small_groups: int = 0
    no_links: int = 0  # notes linked with no other note
    error: str | None = None  # set when the topics couldn't be computed, e.g. GDS is missing


def naming_note(ranked: list[str], by_path: dict[str, dict]) -> dict:
    """The note a topic is named after: its most linked Evergreen or Reference note, else its
    most linked note. Those two are named after an idea or a thing, where a lecture or a book
    with many links is named after a source."""
    return by_path[next((p for p in ranked if by_path[p]["label"] in NAMING_LABELS), ranked[0])]


def build_topics(communities: dict[str, int], notes: Rows, pairs: list[tuple[str, str]], min_size: int) -> TopicClusters:
    """Topics from each linked note's group, every note's `{path, title, label,
    subtype}`, and the linked pairs. Every note is counted once: in a topic, in a small
    group, or without links."""
    by_path = {n["path"]: n for n in notes}
    groups: dict[int, list[str]] = defaultdict(list)
    for path, community in communities.items():
        groups[community].append(path)

    links: Counter[str] = Counter()  # per note, inside its group
    inside: Counter[int] = Counter()
    outside: Counter[int] = Counter()
    for a, b in pairs:
        ca, cb = communities[a], communities[b]
        if ca == cb:
            links.update((a, b))
            inside[ca] += 1
        else:
            outside.update((ca, cb))

    topics = []
    small = [paths for paths in groups.values() if len(paths) < min_size]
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
    topics.sort(key=lambda t: (-t.size, t.key))
    return TopicClusters(
        topics=topics, in_topics=sum(t.size for t in topics), in_small_groups=sum(map(len, small)),
        small_groups=len(small), no_links=len(by_path) - len(communities),
    )


def communities_of(client: GraphClient, settings: Settings) -> dict[str, int]:
    """Each linked note's group, from Leiden on a temporary GDS graph."""
    cfg = settings.topics
    graph = f"vaultgraph-topics-{uuid.uuid4().hex[:12]}"
    try:
        client.run_cypher(load_query("topic_clusters/project"), graph=graph, typed_weight=cfg.typed_weight,
                          typed=[relation_type(r) for r in settings.relations.vocabulary])
        rows = client.run_cypher(load_query("topic_clusters/leiden"), graph=graph, gamma=cfg.gamma, seed=cfg.seed)
    finally:
        drop_gds_graph(client, graph)
    return {r["path"]: r["community"] for r in rows}


def topic_clusters(client: GraphClient, settings: Settings) -> TopicClusters:
    if not gds_available(client):
        return TopicClusters(error=GDS_MISSING)
    pairs = [(r["a"], r["b"]) for r in client.run_named("topic_clusters/pairs")]
    # GDS can't run on a graph with no relationships.
    communities = communities_of(client, settings) if pairs else {}
    return build_topics(communities, client.run_named("topic_clusters/notes"), pairs, settings.topics.min_size)


def cached_topic_clusters(rt: Runtime) -> TopicClusters:
    return rt.cached("topic_clusters", graph_stamp(rt.client), lambda: topic_clusters(rt.client, rt.settings))
