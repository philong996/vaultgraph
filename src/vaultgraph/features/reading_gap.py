"""Reading gap: Literature notes not yet turned into Evergreen notes, block by block.

`reading_gap()` lists the Literature notes with no Evergreen link, and every one
with blocks to review. `note_blocks()` puts each block of one note next to the notes
that already hold its idea.

A block is a chunk cut from a `chunking.split_by_block` section: a top-level
bullet with its nested lines, or a paragraph (`:Chunk:Block`). For a note of a
`blocks.from` entity (Literature by default), each block is compared with the
notes of the `blocks.to` entities (Evergreen by default):

- **linked**: a link anywhere in the block (nested lines included) points at a
  `to` note;
- **short**: not linked, and under `blocks.min_tokens`: listed, not matched, since
  a few words make a vector that scores high against anything sharing a word;
- **similar**: not linked, and its closest `to` note scores `blocks.min_score` or more;
- **new**: none of these.

A block lists the `to` notes it links, then up to `blocks.matches` other `to` notes
scoring `blocks.min_match_score` or more, closest first.

Like the missing links, everything comes from the stored chunk vectors: no model
is loaded and nothing is written. `note_blocks()` reads one note;
`evaluate_blocks()` measures, on the blocks already linked to one `to` note, how
often the vectors alone put that note first, which is what `min_score` and
`min_tokens` are set from.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel

from vaultgraph.config import BlocksConfig, Settings
from vaultgraph.features.common import Rows
from vaultgraph.graph.client import GraphClient
from vaultgraph.features.missing_links import (
    NotFound,
    RecallAtK,
    excerpt,
    graph_stamp,
    recall_at,
    require_index,
)

if TYPE_CHECKING:
    from vaultgraph.runtime import Runtime

State = Literal["linked", "short", "similar", "new"]
STATES: tuple[State, ...] = ("linked", "short", "similar", "new")
RECALL_K = [1, 3]


class ReadingGapRow(BaseModel):
    path: str
    subtype: str | None
    status: str | None
    words: int
    empty: bool
    blocks: int  # blocks of its Content (chunking.split_by_block), 0 before the first embed
    linked_blocks: int  # those linking a note of a blocks.to entity


class BlockMatch(BaseModel):
    """A note of a `to` entity close to a block, or linked from it."""

    path: str
    label: str  # its entity, one of blocks.to
    score: float | None  # its closest chunk to the block; None when it has no chunks
    heading: str  # that chunk's heading path
    excerpt: str  # that chunk's text, cut
    linked: bool  # the block links this note
    empty: bool  # the note has no text yet


class Block(BaseModel):
    block: int  # index in the note, from 0
    heading_path: str
    text: str  # the block as written; the parts of a split block joined
    tokens: int  # tokens of the text, the title prefix left out
    state: State
    unresolved: list[str]  # link keys on the block that match no note
    matches: list[BlockMatch]


class NoteBlocks(BaseModel):
    path: str
    label: str | None  # the note's entity
    applies: bool  # its entity is in blocks.from: its blocks are matched (it may have none yet)
    min_score: float
    min_match_score: float  # unlinked notes scoring less are not listed
    min_tokens: int
    blocks: list[Block]
    counts: dict[str, int]  # per state, every state present


# --- Pure: rows -> blocks ---------------------------------------------------------------


@dataclass
class _Block:
    block: int
    heading_path: str
    texts: list[str] = field(default_factory=list)
    tokens: int = 0
    nearest: dict[str, dict[str, Any]] = field(default_factory=dict)  # path -> best row
    linked: dict[str, dict[str, Any]] = field(default_factory=dict)  # path -> row, `to` notes only
    keys: dict[str, bool] = field(default_factory=dict)  # link key -> some note has it


def merge_chunks(chunks: list[dict[str, Any]]) -> dict[int, _Block]:
    """Block chunks in order -> one entry per block; the parts of a split block are joined."""
    out: dict[int, _Block] = {}
    for c in chunks:
        b = out.setdefault(c["block"], _Block(c["block"], c["heading_path"] or ""))
        b.texts.append(c["text"])
        b.tokens += c["text_tokens"] or 0
        for k in c["link_keys"] or []:
            b.keys.setdefault(k, False)
    return out


def _keep_best(into: dict[str, dict[str, Any]], row: dict[str, Any]) -> None:
    old = into.get(row["path"])
    if old is None or (row["score"] or -1) > (old["score"] or -1):
        into[row["path"]] = row


def add_nearest(blocks: dict[int, _Block], rows: list[dict[str, Any]]) -> None:
    for r in rows:
        if r["block"] in blocks:
            _keep_best(blocks[r["block"]].nearest, r)


def add_linked(blocks: dict[int, _Block], rows: list[dict[str, Any]], to: list[str]) -> None:
    for r in rows:
        b = blocks.get(r["block"])
        if b is None or r["path"] is None:
            continue
        b.keys[r["key"]] = True
        if r["label"] in to:
            _keep_best(b.linked, r)


def _match(r: dict[str, Any], linked: bool) -> BlockMatch:
    return BlockMatch(
        path=r["path"], label=r["label"], score=r["score"], heading=r["heading"] or "",
        excerpt=excerpt(r["text"]), linked=linked, empty=bool(r["empty"]),
    )


def to_block(b: _Block, cfg: BlocksConfig) -> Block:
    linked = [_match(r, True) for r in sorted(b.linked.values(), key=lambda r: -(r["score"] or -1))]
    best = max((r["score"] for r in b.nearest.values()), default=None)
    if linked:
        state: State = "linked"
    elif b.tokens < cfg.min_tokens:
        state = "short"
    elif best is not None and best >= cfg.min_score:
        state = "similar"
    else:
        state = "new"
    matches = list(linked)
    if state != "short":
        near = sorted(b.nearest.values(), key=lambda r: -r["score"])
        kept = [r for r in near if r["path"] not in b.linked and r["score"] >= cfg.min_match_score]
        matches += [_match(r, False) for r in kept[: cfg.matches]]
    return Block(
        block=b.block, heading_path=b.heading_path, text="\n".join(b.texts), tokens=b.tokens, state=state,
        unresolved=[k for k, found in b.keys.items() if not found], matches=matches,
    )


def count_states(blocks: list[Block]) -> dict[str, int]:
    counts = dict.fromkeys(STATES, 0)
    for b in blocks:
        counts[b.state] += 1
    return counts


# --- Feature functions --------------------------------------------------------------------


def reading_gap(client: GraphClient, settings: Settings) -> Rows:
    """Literature notes with no Evergreen link, and every Literature note with blocks to review."""
    return client.run_named("reading_gap/literature", to=settings.blocks.to)



def _rows(client: GraphClient, cfg: BlocksConfig, paths: list[str], blocks: dict[str, dict[int, _Block]]) -> None:
    """Fill the nearest and linked notes of the blocks of `paths`."""
    for r in client.run_named("reading_gap/nearest", paths=paths, neighbours=cfg.neighbours, to=cfg.to):
        add_nearest(blocks[r["source"]], [r])
    keys = [{"source": p, "block": i} for p in paths for i, b in blocks[p].items() if b.keys]
    if keys:
        by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in client.run_named("reading_gap/linked", rows=keys):
            by_source[r["source"]].append(r)
        for p, rows in by_source.items():
            add_linked(blocks[p], rows, cfg.to)


def note_blocks(client: GraphClient, settings: Settings, path: str) -> NoteBlocks:
    """Each block of one note with its state and its closest `to` notes. A note of
    another entity, or without block chunks, has no blocks. Raises NotFound, NoIndex."""
    require_index(client)
    cfg = settings.blocks
    note = client.run_named("reading_gap/note", path=path)[0]
    if not note["found"]:
        raise NotFound(f"no note at {path}")
    blocks: list[Block] = []
    applies = note["label"] in cfg.from_
    if applies and note["chunks"]:
        merged = {path: merge_chunks(note["chunks"])}
        _rows(client, cfg, [path], merged)
        blocks = [to_block(b, cfg) for b in merged[path].values()]
    return NoteBlocks(
        path=path, label=note["label"], applies=applies, min_score=cfg.min_score,
        min_match_score=cfg.min_match_score, min_tokens=cfg.min_tokens,
        blocks=blocks, counts=count_states(blocks),
    )


# --- Evaluation -----------------------------------------------------------------------------


class ScoreSpread(BaseModel):
    count: int
    p10: float | None
    median: float | None
    p90: float | None


class BlocksEval(BaseModel):
    notes: int  # notes of the `from` entities with blocks
    blocks: int
    short: int  # blocks under min_tokens with no link to a `to` note
    evaluated: int  # blocks of min_tokens or more linked to exactly one `to` note
    recall: list[RecallAtK]  # that note's rank among the block's nearest `to` notes, links ignored
    linked_score: ScoreSpread  # the linked note's score
    best_other_score: ScoreSpread  # the best score of any other `to` note
    short_evaluated: int  # the same, for blocks under min_tokens
    short_recall: list[RecallAtK]
    unlinked: int  # blocks of min_tokens or more with no link to a `to` note
    unlinked_similar: int  # of those, at or above min_score: what the panel would call similar
    min_score: float
    min_tokens: int


def spread(scores: list[float]) -> ScoreSpread:
    if not scores:
        return ScoreSpread(count=0, p10=None, median=None, p90=None)
    if len(scores) == 1:
        return ScoreSpread(count=1, p10=scores[0], median=scores[0], p90=scores[0])
    q = statistics.quantiles(scores, n=10, method="inclusive")
    return ScoreSpread(count=len(scores), p10=q[0], median=statistics.median(scores), p90=q[-1])


def rank_among(nearest: dict[str, dict[str, Any]], target: str) -> int | None:
    """1-based rank of `target` among a block's nearest notes by score; None if not among them."""
    ordered = sorted(nearest.values(), key=lambda r: -r["score"])
    for i, r in enumerate(ordered, 1):
        if r["path"] == target:
            return i
    return None


def evaluate(blocks: list[_Block], cfg: BlocksConfig) -> BlocksEval:
    """Pure: the evaluation over blocks with their nearest and linked notes filled."""
    ranks: list[int | None] = []
    short_ranks: list[int | None] = []
    linked_scores: list[float] = []
    other_scores: list[float] = []
    short = unlinked = similar = 0
    for b in blocks:
        is_short = b.tokens < cfg.min_tokens
        if not b.linked:
            if is_short:
                short += 1
                continue
            unlinked += 1
            best = max((r["score"] for r in b.nearest.values()), default=None)
            similar += best is not None and best >= cfg.min_score
            continue
        if len(b.linked) != 1:
            continue
        (target, row), = b.linked.items()
        rank = rank_among(b.nearest, target)
        (short_ranks if is_short else ranks).append(rank)
        if is_short:
            continue
        if row["score"] is not None:
            linked_scores.append(row["score"])
        others = [r["score"] for p, r in b.nearest.items() if p != target]
        if others:
            other_scores.append(max(others))
    return BlocksEval(
        notes=0, blocks=len(blocks), short=short, evaluated=len(ranks), recall=recall_at(ranks, RECALL_K),
        linked_score=spread(linked_scores), best_other_score=spread(other_scores),
        short_evaluated=len(short_ranks), short_recall=recall_at(short_ranks, RECALL_K),
        unlinked=unlinked, unlinked_similar=similar, min_score=cfg.min_score, min_tokens=cfg.min_tokens,
    )


def evaluate_blocks(client: GraphClient, settings: Settings) -> BlocksEval:
    """How well the vectors alone find the `to` note a block already links. Raises NoIndex."""
    require_index(client)
    cfg = settings.blocks
    paths = [r["path"] for r in client.run_named("reading_gap/sources", labels=cfg.from_)]
    merged: dict[str, dict[int, _Block]] = {}
    for p in paths:
        note = client.run_named("reading_gap/note", path=p)[0]
        merged[p] = merge_chunks(note["chunks"])
    for start in range(0, len(paths), 20):
        _rows(client, cfg, paths[start : start + 20], merged)
    result = evaluate([b for bs in merged.values() for b in bs.values()], cfg)
    return result.model_copy(update={"notes": len(paths)})


def cached_evaluation(rt: Runtime) -> BlocksEval:
    require_index(rt.client)
    return rt.cached("blocks_eval", graph_stamp(rt.client), lambda: evaluate_blocks(rt.client, rt.settings))
