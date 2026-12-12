"""Missing link suggestions: notes whose chunks are close but which have no edge between them.

Everything starts from the chunk vectors stored by `vaultgraph embed`, so no model is
loaded, and nothing is written: the suggestions are computed when read.

- `all_pairs()` asks the vector index, once per chunk, for its nearest chunks, and
  merges the two directions of each note pair (`merge_directions()`).
- `missing_links()` keeps the unlinked pairs above `min_score`, best first (`rank_pairs()`).
- `evaluate()` measures recall@k on the typed relations already written: each is
  treated in turn as unwritten, and its target is ranked among its source's
  unlinked neighbours (`rank_of()`).
- `similar_notes()` is the nearest notes to one note, linked or not.
- `pair_detail()` is one pair in full: every chunk of A scored against every chunk
  of B, and the notes already linked to both.
- `missing_link_pairs()` and `cached_evaluation()` are the two passes over all pairs
  as a long-running interface reads them: cached in its `Runtime` until a sync or an
  embed changes the graph stamp.

A score is a cosine similarity between two chunks. It only ranks pairs: with this
model even unrelated notes score high, so the cut-offs are settings.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from vaultgraph.config import Settings
from vaultgraph.embed import store
from vaultgraph.graph.client import GraphClient
from vaultgraph.text import note_title, relation_name, relation_type

if TYPE_CHECKING:
    from vaultgraph.runtime import Runtime

EXCERPT = 200  # characters of a chunk shown beside a pair


class MissingLink(BaseModel):
    rank: int  # 1 = best
    a: str  # vault-relative paths, a < b
    b: str
    a_label: str | None = None
    a_subtype: str | None = None
    b_label: str | None = None
    b_subtype: str | None = None
    score: float  # best chunk-to-chunk cosine score
    a_heading: str = ""  # the chunks behind the score; their text is in pair_detail()
    b_heading: str = ""
    possible_duplicate: bool = False


class SimilarNote(BaseModel):
    path: str
    label: str | None = None
    subtype: str | None = None
    score: float
    from_heading: str = ""  # the chunk of this note behind the score
    from_excerpt: str = ""
    to_heading: str = ""  # the chunk of the similar note
    to_excerpt: str = ""
    linked: bool  # an edge of any type joins the two notes
    possible_duplicate: bool = False  # score at or above duplicate_score, as in the missing links


class ChunkText(BaseModel):
    uid: str
    heading: str = ""
    text: str = ""  # the whole chunk


class ChunkPair(BaseModel):
    score: float
    a: ChunkText
    b: ChunkText


class LinkEdge(BaseModel):
    source: str  # the note the link is written in
    target: str
    type: str  # BELONG_TO, LINKS_TO, ...
    source_label: str | None = None
    target_label: str | None = None


class LinkedToBoth(BaseModel):
    path: str
    label: str | None = None
    edges: list[LinkEdge]  # its links with A, then with B, as written; LINKS_TO only for an untyped link


class PairDetail(BaseModel):
    a: str
    b: str
    a_label: str | None = None
    a_subtype: str | None = None
    b_label: str | None = None
    b_subtype: str | None = None
    linked: bool  # an edge already joins them (a pair opened from Similar notes)
    score: float | None  # the best chunk pair's; None when either note has no chunks
    possible_duplicate: bool
    paste_into_a: str
    paste_into_b: str
    chunk_pairs: list[ChunkPair]  # every chunk of A against every chunk of B, best first
    linked_to_both: list[LinkedToBoth]


class RecallAtK(BaseModel):
    k: int
    found: int  # held-out relations ranked within the top k
    recall: float  # found / evaluated; 0 when nothing was evaluated


class RelationRecall(BaseModel):
    relation: str  # as written: "belong-to"
    evaluated: int
    recall: list[RecallAtK]


class MissingLinkEval(BaseModel):
    relations: int  # typed relations of the evaluated types
    evaluated: int  # those joining two notes with chunks
    not_embedded: int  # those touching a note without chunks
    model: str | None  # the model id stored on the chunks
    recall: list[RecallAtK]
    by_relation: list[RelationRecall]


@dataclass(frozen=True)
class Pair:
    """A note pair, a < b, with the chunk pair behind its best score."""

    a: str
    b: str
    score: float
    a_chunk: str
    b_chunk: str
    linked: bool


# --- Pure steps -------------------------------------------------------------------


def merge_directions(rows: Iterable[dict[str, Any]]) -> dict[tuple[str, str], Pair]:
    """Directed rows (a's chunk asked the index, b's answered) to one pair per two notes,
    a < b, keeping the higher score and its chunks."""
    pairs: dict[tuple[str, str], Pair] = {}
    for r in rows:
        if r["a"] < r["b"]:
            p = Pair(r["a"], r["b"], r["score"], r["a_chunk"], r["b_chunk"], r["linked"])
        else:
            p = Pair(r["b"], r["a"], r["score"], r["b_chunk"], r["a_chunk"], r["linked"])
        key = (p.a, p.b)
        if key not in pairs or p.score > pairs[key].score:
            pairs[key] = p
    return pairs


def rank_pairs(pairs: Iterable[Pair], min_score: float) -> list[Pair]:
    """The unlinked pairs at or above `min_score`, best first (ties by path, so the order is stable)."""
    kept = [p for p in pairs if not p.linked and p.score >= min_score]
    return sorted(kept, key=lambda p: (-p.score, p.a, p.b))


def neighbours(pairs: Iterable[Pair]) -> dict[str, list[tuple[str, float, bool]]]:
    """Each note's neighbours, best first: (path, score, linked)."""
    out: dict[str, list[tuple[str, float, bool]]] = defaultdict(list)
    for p in pairs:
        out[p.a].append((p.b, p.score, p.linked))
        out[p.b].append((p.a, p.score, p.linked))
    for lst in out.values():
        lst.sort(key=lambda x: (-x[1], x[0]))
    return out


def rank_of(near: list[tuple[str, float, bool]], target: str) -> int | None:
    """The target's rank among a note's unlinked neighbours, the target itself counted
    as unlinked (held out); None when the index didn't return it."""
    rank = 0
    for path, _, linked in near:
        if path == target:
            return rank + 1
        if not linked:
            rank += 1
    return None


def recall_at(ranks: list[int | None], ks: list[int]) -> list[RecallAtK]:
    out = []
    for k in ks:
        found = sum(1 for r in ranks if r is not None and r <= k)
        out.append(RecallAtK(k=k, found=found, recall=found / len(ranks) if ranks else 0.0))
    return out


def excerpt(text: str | None, limit: int = EXCERPT) -> str:
    one_line = " ".join((text or "").split())
    return one_line if len(one_line) <= limit else one_line[: limit - 1] + "…"


def paste_line(path: str) -> str:
    return f"[[{note_title(path)}]]"


# --- Feature functions --------------------------------------------------------------


class NotFound(LookupError):
    """A path given is not a note."""


class NoIndex(LookupError):
    """No vector index yet, so nothing to compare."""


NO_INDEX = "no chunk_embedding index yet: run `vaultgraph embed` first"


def has_index(client: GraphClient) -> bool:
    return store.index_dimensions(client) is not None


def require_index(client: GraphClient) -> None:
    if not has_index(client):
        raise NoIndex(NO_INDEX)


def graph_stamp(client: GraphClient) -> str:
    """Changes whenever a sync or an embed changes the graph; the key for cached results."""
    r = client.run_named("missing_links/graph_stamp")[0]
    return "|".join(str(r[k]) for k in ("synced", "notes", "edges", "chunks", "embedded"))


def all_pairs(client: GraphClient, settings: Settings) -> dict[tuple[str, str], Pair]:
    """Every note pair the vector index returns, linked or not: one pass over every chunk."""
    k = settings.suggestions.missing_links.neighbours_per_chunk
    return merge_directions(client.run_named("missing_links/all_pairs", k=k))


def missing_links(client: GraphClient, settings: Settings, pairs: dict[tuple[str, str], Pair]) -> list[MissingLink]:
    """The unlinked pairs at or above `min_score`, best first, with the chunks behind each score."""
    cfg = settings.suggestions.missing_links
    ranked = rank_pairs(pairs.values(), cfg.min_score)
    uids = sorted({u for p in ranked for u in (p.a_chunk, p.b_chunk)})
    chunks = {r["uid"]: r for r in client.run_named("missing_links/chunks", uids=uids)} if uids else {}
    none: dict[str, Any] = {}
    out = []
    for i, p in enumerate(ranked, 1):
        ca, cb = chunks.get(p.a_chunk, none), chunks.get(p.b_chunk, none)
        out.append(MissingLink(
            rank=i, a=p.a, b=p.b,
            a_label=ca.get("label"), a_subtype=ca.get("subtype"), b_label=cb.get("label"), b_subtype=cb.get("subtype"),
            score=p.score,
            a_heading=ca.get("heading") or "", b_heading=cb.get("heading") or "",
            possible_duplicate=p.score >= cfg.duplicate_score,
        ))
    return out


def evaluated_types(settings: Settings) -> list[str]:
    """The typed relations the evaluation holds out: the whole vocabulary."""
    return [relation_type(v) for v in settings.relations.vocabulary]


def evaluate(client: GraphClient, settings: Settings, pairs: dict[tuple[str, str], Pair]) -> MissingLinkEval:
    """Recall@k of the suggestions on the typed relations already written, each held out in turn."""
    ks = sorted(settings.suggestions.evaluation.k)
    relations = client.run_named("missing_links/typed_relations", types=evaluated_types(settings))
    near = neighbours(pairs.values())
    ranks: list[int | None] = []
    by_type: dict[str, list[int | None]] = defaultdict(list)
    for r in relations:
        if not r["embedded"]:
            continue
        rank = rank_of(near.get(r["a"], []), r["b"])
        ranks.append(rank)
        by_type[r["type"]].append(rank)
    models = client.run_named("embed/chunk_models")
    return MissingLinkEval(
        relations=len(relations),
        evaluated=len(ranks),
        not_embedded=len(relations) - len(ranks),
        model=max(models, key=lambda m: m["chunks"])["model"] if models else None,
        recall=recall_at(ranks, ks),
        by_relation=[
            RelationRecall(relation=relation_name(t), evaluated=len(rs), recall=recall_at(rs, ks))
            for t, rs in sorted(by_type.items())
        ],
    )


def note_state(client: GraphClient, path: str) -> tuple[bool, bool]:
    """(the note exists, it has chunks)."""
    r = client.run_named("missing_links/note_exists", path=path)[0]
    return r["found"], r["embedded"]


def similar_notes(client: GraphClient, settings: Settings, path: str, limit: int | None = None) -> list[SimilarNote]:
    """The notes nearest to one note, linked or not; [] for a note without chunks."""
    require_index(client)
    found, embedded = note_state(client, path)
    if not found:
        raise NotFound(f"no note at {path}")
    if not embedded:
        return []
    cfg = settings.suggestions.missing_links
    rows = client.run_named(
        "missing_links/similar_notes", path=path, k=cfg.neighbours_per_chunk, limit=limit or cfg.similar_limit
    )
    return [
        SimilarNote(
            path=r["path"], label=r["label"], subtype=r["subtype"], score=r["score"],
            from_heading=r["from_heading"] or "", from_excerpt=excerpt(r["from_text"]),
            to_heading=r["to_heading"] or "", to_excerpt=excerpt(r["to_text"]),
            linked=r["linked"],
            possible_duplicate=r["score"] >= cfg.duplicate_score,
        )
        for r in rows
    ]


def pair_detail(client: GraphClient, settings: Settings, a: str, b: str) -> PairDetail:
    """One pair in full. The order of `a` and `b` is kept as given."""
    require_index(client)
    if a == b:
        raise ValueError("a and b are the same note")
    notes = client.run_named("missing_links/pair_notes", a=a, b=b)[0]
    missing = [p for p, ok in ((a, notes["a_found"]), (b, notes["b_found"])) if not ok]
    if missing:
        raise NotFound(f"no note at {missing[0]}")
    pairs = [
        ChunkPair(
            score=r["score"],
            a=ChunkText(uid=r["a_uid"], heading=r["a_heading"] or "", text=r["a_text"] or ""),
            b=ChunkText(uid=r["b_uid"], heading=r["b_heading"] or "", text=r["b_text"] or ""),
        )
        for r in client.run_named("missing_links/chunk_pairs", a=a, b=b)
    ]
    score = pairs[0].score if pairs else None
    return PairDetail(
        a=a, b=b,
        a_label=notes["a_label"], a_subtype=notes["a_subtype"], b_label=notes["b_label"], b_subtype=notes["b_subtype"],
        linked=notes["linked"],
        score=score,
        possible_duplicate=score is not None and score >= settings.suggestions.missing_links.duplicate_score,
        paste_into_a=paste_line(b), paste_into_b=paste_line(a),
        chunk_pairs=pairs,
        linked_to_both=[LinkedToBoth(**r) for r in client.run_named("missing_links/linked_to_both", a=a, b=b)],
    )


# --- Cached in a long-running process ------------------------------------------------


def _pairs(rt: Runtime, stamp: str) -> dict[tuple[str, str], Pair]:
    return rt.cached("pairs", stamp, lambda: all_pairs(rt.client, rt.settings))


def missing_link_pairs(rt: Runtime, note: str | None = None, include_duplicates: bool = True) -> list[MissingLink]:
    """The missing links for the graph as it is now, best first, each keeping its rank among all.
    With `note`, only the pairs that hold it; without `include_duplicates`, only pairs below
    `duplicate_score`. Raises NoIndex before the first embed."""
    require_index(rt.client)
    stamp = graph_stamp(rt.client)
    found = rt.cached("missing_links", stamp, lambda: missing_links(rt.client, rt.settings, _pairs(rt, stamp)))
    return [
        m for m in found
        if (note is None or note in (m.a, m.b)) and (include_duplicates or not m.possible_duplicate)
    ]


def cached_evaluation(rt: Runtime) -> MissingLinkEval:
    require_index(rt.client)
    stamp = graph_stamp(rt.client)
    return rt.cached("eval", stamp, lambda: evaluate(rt.client, rt.settings, _pairs(rt, stamp)))
