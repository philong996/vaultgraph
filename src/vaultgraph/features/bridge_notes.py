"""Bridge notes: the notes linked to notes of another topic, those that most routes between
notes depend on first.

Topics are those of `topic_clusters`, and links the same pairs, so a note's connections add up
to the topic map's. Two values describe each note, for any type of note:

- `paths`, betweenness: the share of all pairs of other linked notes whose shortest path runs
  through it. It ranks the list.
- `spread`, the participation coefficient: how evenly its linked notes are shared between topics.

Each note also gets a kind from the two together: a value is high at or above a percentile
(`bridge_notes.high_percentile`) of all bridge notes' values, so the kinds follow the vault as it
grows. High on both is a Key connector, Paths only a Main exit, Spread only a Possible
connection, neither a Local note.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel

from vaultgraph.features.common import NoteRef
from vaultgraph.features.common import kind as note_kind
from vaultgraph.features.missing_links import graph_stamp
from vaultgraph.features.topic_clusters import Pairs, Topic, TopicClusters, TopicNote, cached_topic_clusters, links_graph
from vaultgraph.graph.client import load_query
from vaultgraph.models.domain import NoteLabel
from vaultgraph.runtime import Runtime


class TopicRef(BaseModel):
    key: str
    label: str


class Connection(BaseModel):
    """Another topic, and its notes that a bridge note is linked with."""

    topic: TopicRef
    notes: list[NoteRef]  # by title


Kind = Literal["Key connector", "Main exit", "Possible connection", "Local note"]


class BridgeNote(NoteRef):
    rank: int  # in the whole list, also when the reader filters it
    topic: TopicRef
    paths: float  # 0 to 1
    spread: float  # 0 when all its linked notes are in one topic, nearer 1 the more evenly they are shared
    linked: int  # linked notes in any topic, its own included
    connects: list[Connection]  # most notes first
    kind: Kind


class Cutoffs(BaseModel):
    """Where high starts: the smallest value at or above the percentile of all bridge notes."""

    percentile: int
    paths: float
    spread: float


class BridgeNotes(BaseModel):
    rows: list[BridgeNote] = []
    cutoffs: Cutoffs | None = None  # None without rows
    ranked: int = 0  # notes with a link, whose betweenness was computed
    error: str | None = None  # set when the topics couldn't be computed, e.g. GDS is missing


# --- Pure helpers ----------------------------------------------------------------


def paths_share(score: float, ranked: int) -> float:
    """Betweenness as a share of the pairs of other notes."""
    pairs = (ranked - 1) * (ranked - 2) / 2
    return round(score / pairs, 4) if pairs > 0 else 0.0


def spread(counts: list[int]) -> float:
    """The participation coefficient, from the number of linked notes per topic."""
    total = sum(counts)
    return round(1 - sum((c / total) ** 2 for c in counts), 2) if total else 0.0


def cutoff(values: list[float], percentile: int) -> float:
    """The smallest of the values at or above the percentile, so high is "this value or more" and
    the cut-off is a value a note has."""
    if len(values) < 2:
        return min(values)
    at = statistics.quantiles(values, n=100, method="inclusive")[percentile - 1]
    return min(v for v in values if v >= at)


def kind(paths: float, spread: float, cut: Cutoffs) -> Kind:
    high_paths, high_spread = paths >= cut.paths, spread >= cut.spread
    if high_paths:
        return "Key connector" if high_spread else "Main exit"
    return "Possible connection" if high_spread else "Local note"


def bridge_notes(clusters: TopicClusters, pairs: Pairs, scores: dict[str, float], percentile: int = 75) -> BridgeNotes:
    """The bridge notes, from the linked pairs and the betweenness of every linked note. A link
    to a note in no topic makes no bridge and isn't in the spread."""
    if clusters.error:
        return BridgeNotes(error=clusters.error)
    place: dict[str, tuple[Topic, TopicNote]] = {n.path: (t, n) for t in clusters.topics for n in t.notes}
    topics = {t.key: t for t in clusters.topics}
    linked: dict[str, dict[str, list[TopicNote]]] = defaultdict(lambda: defaultdict(list))  # per note, per topic
    for a, b in pairs:
        if a in place and b in place:
            linked[a][place[b][0].key].append(place[b][1])
            linked[b][place[a][0].key].append(place[a][1])

    def ref(n: TopicNote) -> NoteRef:
        return NoteRef(path=n.path, title=n.title, label=n.label, subtype=n.subtype)

    def topic_ref(key: str) -> TopicRef:
        return TopicRef(key=key, label=topics[key].label)

    found = [p for p, by_topic in linked.items() if set(by_topic) - {place[p][0].key}]
    found.sort(key=lambda p: (-scores.get(p, 0.0), p))
    if not found:
        return BridgeNotes(ranked=len(scores))
    values = {p: (paths_share(scores.get(p, 0.0), len(scores)), spread([len(n) for n in linked[p].values()])) for p in found}
    cut = Cutoffs(
        percentile=percentile,
        paths=cutoff([v[0] for v in values.values()], percentile),
        spread=cutoff([v[1] for v in values.values()], percentile),
    )
    rows = []
    for rank, p in enumerate(found, 1):
        topic, note = place[p]
        others = sorted((k for k in linked[p] if k != topic.key), key=lambda k: (-len(linked[p][k]), k))
        counts = [len(notes) for notes in linked[p].values()]
        rows.append(BridgeNote(
            **ref(note).model_dump(), rank=rank, topic=topic_ref(topic.key),
            paths=values[p][0], spread=values[p][1], linked=sum(counts), kind=kind(*values[p], cut),
            connects=[
                Connection(topic=topic_ref(k), notes=[ref(n) for n in sorted(linked[p][k], key=lambda n: (n.title, n.path))])
                for k in others
            ],
        ))
    return BridgeNotes(rows=rows, cutoffs=cut, ranked=len(scores))


def filter_bridge_notes(result: BridgeNotes, type: NoteLabel | None = None, subtype: str | None = None,
                        kind: Kind | None = None, topic_key: str | None = None) -> list[BridgeNote]:
    """The bridge notes of one type, subtype, kind, or topic, each with the rank it has among all."""
    subtype = note_kind(type, subtype)["subtype"]
    return [
        r for r in result.rows
        if (type is None or r.label == type) and (subtype is None or r.subtype == subtype)
        and (kind is None or r.kind == kind) and (topic_key is None or r.topic.key == topic_key)
    ]


# --- Feature function --------------------------------------------------------------


def cached_bridge_notes(rt: Runtime) -> BridgeNotes:
    def compute() -> BridgeNotes:
        clusters = cached_topic_clusters(rt)
        # GDS can't run on a graph with no relationships.
        pairs = [] if clusters.error else [(r["a"], r["b"]) for r in rt.client.run_named("topic_clusters/pairs")]
        scores: dict[str, float] = {}
        if pairs:
            with links_graph(rt.client, rt.settings) as graph:
                rows = rt.client.run_cypher(load_query("bridge_notes/betweenness"), graph=graph)
            scores = {r["path"]: r["score"] for r in rows}
        return bridge_notes(clusters, pairs, scores, rt.settings.bridge_notes.high_percentile)

    return rt.cached("bridge_notes", graph_stamp(rt.client), compute)
