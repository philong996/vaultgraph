"""`vaultgraph mcp`: a read-only MCP server for chat applications, over HTTP on
127.0.0.1 (`--http`, `make serve-mcp`) or over stdio.

It gives an agent what the graph and the chunk vectors know and Obsidian doesn't: how
a note relates to the notes around it, where it sits in the trees, how two notes
connect, graph health, and search by meaning. Reading, listing, and searching notes by
words is left to an Obsidian MCP server, which the agent runs beside this one; lists
of work (notes to write, links to add) are the web app's.

Each tool resolves its note arguments, calls one feature function, and cuts the result
to what a chat model reads: each note once, no passage it doesn't need, compact JSON.
"""

import functools
import json
import logging
import sys
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Generic, Literal, TypeVar

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, TextContent
from neo4j.exceptions import AuthError, ServiceUnavailable, SessionExpired
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from vaultgraph.config import PATH_QUERY_HOPS, McpConfig, Settings
from vaultgraph.graph import store
from vaultgraph.embedding.embedder import EmbedError
from vaultgraph.features import bridge_notes as bridge_feature
from vaultgraph.features import compass as compass_feature
from vaultgraph.features import find as find_feature
from vaultgraph.features import graph_health as health_feature
from vaultgraph.features import hierarchy as hierarchy_feature
from vaultgraph.features import hubs as hubs_feature
from vaultgraph.features import missing_links as ml
from vaultgraph.features import note_topic as note_topic_feature
from vaultgraph.features import orphans as orphans_feature
from vaultgraph.features import reading_gap as reading_gap_feature
from vaultgraph.features import relationship as relationship_feature
from vaultgraph.features import search as search_feature
from vaultgraph.features import topic_map as topic_map_feature
from vaultgraph.features.bridge_notes import BridgeNote, Cutoffs, TopicRef
from vaultgraph.features.bridge_notes import Kind as BridgeKind
from vaultgraph.features.common import NoteRef
from vaultgraph.features.compass import Compass
from vaultgraph.features.graph_health import LabelCount, SubtypeCount
from vaultgraph.features.hierarchy import Below, TreePath
from vaultgraph.features.hubs import Hubs
from vaultgraph.features.linked_notes import Bridge
from vaultgraph.features.note_topic import NoteTopicInfo
from vaultgraph.features.orphans import OrphanRow
from vaultgraph.features.reading_gap import State
from vaultgraph.features.relationship import NotePath, PathExplanation
from vaultgraph.features.topic_clusters import NoTopics, cached_topic_clusters
from vaultgraph.features.topic_map import TopicTable
from vaultgraph.models.domain import LINKS_TO, NoteLabel
from vaultgraph.runtime import Runtime
from vaultgraph.text import note_title

log = logging.getLogger("vaultgraph.mcp")

HOST = "127.0.0.1"
PATH = "/mcp"
SHUTDOWN_SECONDS = 3  # the longest open connections may delay stopping the HTTP server

T = TypeVar("T")

INSTRUCTIONS = """\
vaultgraph: the graph of one Obsidian vault (a personal knowledge base), and search by meaning over its notes. Read-only.

Use this server to understand how the notes connect: how a note relates to the notes around it, where it sits in the trees of broader and narrower ideas, how two notes connect, which topics the links form and which notes connect them, which notes are central or unconnected, and which notes discuss a subject. It doesn't return a note's full text: read a note through the Obsidian MCP server, by the `path` given here. Lists of work (notes to write, links to add, Literature notes to process) are in the vaultgraph web app, not here.

## The vault
- Notes are in Vietnamese and English. Search in the language of the notes you want, or try both.
- Each note has a type: Evergreen (the author's own ideas, with a subtype: concept, argument, question, procedure, method, theory, model), Literature (notes on books, articles, courses), Reference (people, organisations, places, events), or Artifact.
- Notes connect by typed relations written as `(relation:: [[Note]])`, such as belong-to, instance-of, lead-to; by frontmatter fields that name a note; and by plain [[links]] with no type.
- The links group the notes into topics, found from the links rather than folders or tags, and computed again after each sync. A topic is named by the title of its most linked Evergreen or Reference note, which is not a summary: don't describe a topic from its name.

## Pick a tool by the question
- To start: `overview` gives the counts, the failing health checks, the last sync, and whether search by meaning is available.
- One note: `note_compass` sorts its relations by meaning (broader, narrower, alike, contrasting) and lists its plain links; `note_tree` shows its place in the belong-to, instance-of, and contribute-to trees; `note_topic` its topic and the other topics it connects. To understand a note, call `note_compass` and `note_topic` together.
- Two notes: `explain_path` shows how they connect through the graph.
- Notes about a subject, or related to a note: `semantic_search` matches by meaning, across both languages; for a note, search for its title or main idea. For exact words, use the Obsidian server's search.
- A Literature note: `extraction_coverage` shows which of its blocks an Evergreen note already covers.
- The topics the links form: `topics` is a table of them to start from; `bridge_notes` lists the notes that connect them.
- The shape of the graph: `hub_notes` lists the most central notes; `orphans` the notes with text that nothing connects.
- `semantic_search`, `hub_notes`, `orphans`, and `bridge_notes` take `type` and `subtype` to keep one kind of note, such as only Evergreen concepts: ask for it rather than filtering a longer list.

## Conventions
- A note argument takes the note's vault path (`Folder/Title.md`) or its title, in any case, with or without accents. If a title matches several notes, the error lists their paths: call again with one of them.
- Cite a note as [[Title]], its file name without `.md`.
- `orphans` and `bridge_notes` return `limit` rows from `offset`, with `total` and `has_more`. For more rows, call again with a higher `offset`.
- Text from `semantic_search` and `extraction_coverage` is an excerpt: the start of a passage. Read the whole note through the Obsidian server before quoting or summarising it.
- An error says what to do, such as start Neo4j or run `vaultgraph embed`. Tell the user; don't retry the same call.
"""

NEO4J_DOWN = "Neo4j is not reachable at {uri}: start it with `make up`."
NO_TOPICS = "{error}: start Neo4j with the GDS plugin (`make up`)."
NO_INDEX = "No chunk index yet: run `vaultgraph embed`."
NO_MODEL = "The embedding model isn't installed in this environment: start the server with `--extra embed`."

class NoNote(LookupError):
    """A resolved note is gone by the time it is read."""


NOT_FOUND = (find_feature.NoteNotFound, find_feature.AmbiguousNote, ml.NotFound, relationship_feature.NotFound,
             topic_map_feature.NotInTopic, NoNote)

NoteArg = Annotated[str, Field(description="The note's vault path (Folder/Title.md) or its title, any case, accents optional")]
Limit = Annotated[int | None, Field(ge=1, description="Rows to return; default and maximum in the server's settings")]
Offset = Annotated[int, Field(ge=0, description="Rows to skip, to read the next page")]
TypeArg = Annotated[NoteLabel | None, Field(description="Only notes of this type; every type when left out")]
SubtypeArg = Annotated[str | None, Field(description=(
    "Only notes of this subtype, such as concept or book (`overview` lists them by type), any case; "
    "any subtype when left out"))]

TopicArg = Annotated[str | None, Field(description="Only bridge notes in this topic: its `key`, its name, or any note in it")]


# --- Records only the MCP server returns ------------------------------------------


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int  # rows in all
    offset: int
    has_more: bool  # rows left after these: call again with offset + len(items)


class BridgeRow(BaseModel):
    """`BridgeNote` with each linked note as its path."""

    path: str
    label: str | None
    subtype: str | None
    rank: int
    topic: TopicRef
    paths: float
    spread: float
    kind: BridgeKind
    connects: list[Bridge]


class BridgePage(Page[BridgeRow]):
    cutoffs: Cutoffs | None  # where high starts; None when no note connects topics
    ranked: int  # notes with a link, the bridge notes among them


class FailingCheck(BaseModel):
    title: str
    failing: int  # rows that fail it; the web app's Graph health lists them


class TypeCount(BaseModel):
    type: str
    edges: int


class Overview(BaseModel):
    last_synced_at: datetime | None
    notes: int
    empty_notes: int
    edges: int  # note-to-note edges of every type
    unresolved_targets: int  # distinct link targets with no note
    by_label: list[LabelCount]
    by_subtype: list[SubtypeCount]
    edges_by_type: list[TypeCount]
    failing_checks: list[FailingCheck]  # empty when the graph is healthy
    duplicate_titles: int
    chunk_index: bool  # whether semantic_search and extraction_coverage can run
    chunks: int


class Step(BaseModel):
    """One step of a path, the notes as vault paths."""

    model_config = ConfigDict(populate_by_name=True)

    from_: str = Field(alias="from")
    relation: str  # as the vault writes it: belong-to; links-to for a plain link
    to: str
    forward: bool  # false: the edge is written in `to`, pointing at `from`
    evidence: str | None = None  # the line a relation is written on, or the sections a link is in


class Path(BaseModel):
    steps: list[Step]


class Trees(BaseModel):
    """`HierarchyFocus` without `selected`: the web app picks a tree to show, a model reads
    every tree."""
    path: str
    paths: list[TreePath]
    size: int
    relations_below: dict[str, int]
    below: list[Below]
    cycles: list[list[str]]


class Explanation(BaseModel):
    a: str
    b: str
    hops: int  # the longest path asked for
    distance: int | None  # steps on the shortest path, up to 12; None: no path
    paths: list[Path]  # the shortest paths, typed-richest first
    more_paths: int  # shortest paths left out
    typed_path: Path | None  # a path of typed relations only, when none of `paths` is one
    a_linked: bool  # whether each end has any edge
    b_linked: bool


class SearchHit(BaseModel):
    path: str
    title: str
    heading_path: str
    excerpt: str = Field(description="The start of the passage; may stop before the part that matched")
    cut: bool = Field(description="The passage goes on past the excerpt: read the note at `path` "
                                  "through the Obsidian MCP server for the rest")
    score: float


class SearchResults(BaseModel):
    query: str
    hits: list[SearchHit]


class BlockNote(BaseModel):
    path: str
    label: str
    score: float | None  # None: the note has no text yet
    linked: bool  # the block links this note


class BlockRow(BaseModel):
    block: int  # index in the note, from 0
    heading_path: str
    text: str
    state: State
    unresolved: list[str]  # links on the block to notes that don't exist
    matches: list[BlockNote]


class Blocks(BaseModel):
    note: NoteRef
    applies: bool  # false: the note isn't a Literature note, so its blocks aren't matched
    min_score: float  # an unlinked note scoring this or more makes a block `similar`
    min_match_score: float  # unlinked notes scoring less aren't listed
    counts: dict[str, int]  # blocks per state, over every block
    blocks: list[BlockRow]
    excerpt_chars: int = Field(description="Block texts longer than this are cut, ending in \"…\": read the "
                                           "note through the Obsidian MCP server for its full text")


# --- Presentation helpers ----------------------------------------------------------


def limit_of(limit: int | None, cfg: McpConfig, default: int | None = None) -> int:
    return min(limit or default or cfg.default_limit, cfg.max_limit)


def page(rows: list[T], limit: int | None, offset: int, cfg: McpConfig) -> Page[T]:
    n = limit_of(limit, cfg)
    items = rows[offset:offset + n]
    return Page(items=items, total=len(rows), offset=offset, has_more=offset + len(items) < len(rows))


def bridge_row(b: BridgeNote) -> BridgeRow:
    return BridgeRow(path=b.path, label=b.label, subtype=b.subtype, rank=b.rank, topic=b.topic, paths=b.paths,
                     spread=b.spread, kind=b.kind, connects=note_topic_feature.connections(b))


def cut(text: str, chars: int) -> tuple[str, bool]:
    """`text` cut to about `chars` characters at a word boundary, ending in "…"; and whether it was cut."""
    text = text.strip()
    if len(text) <= chars:
        return text, False
    head = text[:chars]
    return (head.rsplit(None, 1)[0] if " " in head else head) + "…", True


def compact(result: BaseModel) -> CallToolResult:
    """The result as structured content, and as compact JSON text: indentation is a third of
    an indented result, and the model reads every character."""
    data = result.model_dump(mode="json", by_alias=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return CallToolResult(content=[TextContent(type="text", text=text)], structured_content=data)


def path_of(p: NotePath) -> Path:
    """A path as steps, each note once by its vault path. Where two edges join a step's notes,
    the typed one is shown."""
    steps = []
    for s in p.steps:
        e = next((e for e in s.edges if e.type != LINKS_TO), s.edges[0])
        evidence = e.evidence or "; ".join(e.sections) or (f"frontmatter: {e.field}" if e.field else None)
        steps.append(Step(from_=s.source.path, relation=e.relation, to=s.target.path, forward=e.forward,
                          evidence=evidence))
    return Path(steps=steps)


def explanation(x: PathExplanation, max_paths: int) -> Explanation:
    """`explain_path`'s result: at most `max_paths` paths, and the typed-only path kept when
    it was among those cut."""
    shown, cut_off = x.paths[:max_paths], x.paths[max_paths:]
    typed = x.typed_path
    if typed is None and not any(p.typed_steps == len(p.steps) for p in shown):
        typed = next((p for p in cut_off if p.typed_steps == len(p.steps)), None)
    return Explanation(
        a=x.a.path, b=x.b.path, hops=x.hops, distance=x.distance, paths=[path_of(p) for p in shown],
        more_paths=x.more_paths + len(cut_off), typed_path=path_of(typed) if typed else None,
        a_linked=x.a_linked, b_linked=x.b_linked,
    )


def message(e: Exception, settings: Settings) -> str | None:
    """What the agent is told for a failure it can act on; None for a bug."""
    if isinstance(e, (ServiceUnavailable, SessionExpired, AuthError)):
        return NEO4J_DOWN.format(uri=settings.neo4j.uri)
    if isinstance(e, (ml.NoIndex, search_feature.NoIndex)):
        return NO_INDEX
    if isinstance(e, NoTopics):
        return NO_TOPICS.format(error=e)
    if isinstance(e, ImportError):
        return NO_MODEL
    if isinstance(e, ValidationError):
        return None
    if isinstance(e, (EmbedError, ValueError, NOT_FOUND)):
        return str(e)
    return None


def guarded(settings: Settings) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Known failures become tool errors with a message that says what to do."""

    def wrap(fn: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(fn)
        def call(*args, **kwargs) -> T:
            try:
                return fn(*args, **kwargs)
            except Exception as e:
                text = message(e, settings)
                if text is None:
                    raise
                raise ToolError(text) from e

        return call

    return wrap


# --- The server ----------------------------------------------------------------------


def build_server(rt: Runtime) -> MCPServer:
    s = rt.settings
    cfg = s.mcp
    g = rt.client
    server = MCPServer(name="vaultgraph", instructions=INSTRUCTIONS)
    safe = guarded(s)

    def tool(fn):
        """Register `fn` as a tool: its errors guarded, its result sent compact. The schema
        comes from `fn`'s signature, which `functools.wraps` keeps."""
        checked = safe(fn)

        @functools.wraps(fn)
        def call(*args: Any, **kwargs: Any):
            return compact(checked(*args, **kwargs))

        return server.tool()(call)

    def resolve(ref: str) -> NoteRef:
        return find_feature.resolve_note(g, ref)

    # --- The graph ---

    @tool
    def overview() -> Overview:
        """Start here: how many notes of each type and subtype, edges by relation, when the
        graph was last synced, the health checks that fail (none when the graph is healthy),
        and whether the chunk index exists, which `semantic_search` and `extraction_coverage`
        need."""
        h = health_feature.report(g, s)
        return Overview(
            **h.model_dump(include={"last_synced_at", "notes", "empty_notes", "edges", "unresolved_targets",
                                    "by_label", "by_subtype"}),
            edges_by_type=[TypeCount(type=e.type, edges=e.edges) for e in h.edges_by_type],
            failing_checks=[FailingCheck(title=c.title, failing=len(c.rows)) for c in h.checks if not c.passed],
            duplicate_titles=len(h.duplicate_titles),
            chunk_index=ml.has_index(g),
            chunks=store.chunk_count(g),
        )

    @tool
    def note_compass(note: NoteArg) -> Compass:
        """A note's links, sorted by what they mean. `north`: broader ideas, and what it follows
        from. `south`: narrower ideas, and what it leads to, raises, or depends on. `west`: alike.
        `east`: contrasting. `label` is the relation as read from this note; `direction` is `out`
        when this note wrote it, `in` when the other did, `both` when it reads the same either
        way. An empty side has `hints`: keywords for what could go there. The sides hold typed
        relations only: `links_out` / `links_in` are the plain links to notes with no other
        relation, `other` the frontmatter edges, `unresolved` links to notes that don't exist."""
        ref = resolve(note)
        found = compass_feature.compass(g, s, ref.path)
        if found is None:
            raise NoNote(f"no note at {ref.path}")
        return found

    @tool
    def note_tree(
        note: NoteArg,
        down: Annotated[int, Field(ge=1, le=hierarchy_feature.MAX_DEPTH, description="Levels below the note to list")] = 2,
    ) -> Trees:
        """Where a note sits in the trees of belong-to, instance-of, and contribute-to relations
        (child -> parent). A note can sit in several trees, and `paths` lists every one: each
        path from a root down to the note, one per tree (more when it has two parents in a
        tree), the largest tree first; each with the note's level, the tree's size and depth,
        the ancestors (root first) with their siblings, and the note's own parent relation and
        siblings. `below`: the notes under it, the same in every tree, `down` levels deep,
        `truncated` where more lie deeper. `size` counts every note below it;
        `relations_below` counts the edges below it by relation. `cycles`: cycles that hold
        the note. A note in no tree has no paths."""
        ref = resolve(note)
        found = hierarchy_feature.hierarchy_focus(g, s, ref.path, None, down)
        if found is None:
            raise NoNote(f"no note at {ref.path}")
        return Trees(**found.model_dump(exclude={"selected"}))

    @tool
    def explain_path(
        a: NoteArg,
        b: NoteArg,
        hops: Annotated[int | None, Field(ge=1, le=PATH_QUERY_HOPS,
                                          description="Longest path to show; default from the server's settings")] = None,
    ) -> Explanation:
        """How two notes are connected: the shortest paths between them over every edge in
        either direction, at most a few, paths with more typed relations first. Each path is a
        list of steps `{from, relation, to, forward, evidence}`: `forward` is false when the
        edge is written in `to`, pointing at `from`; `evidence` is the line a typed relation is
        written on, or the sections a plain link is in. Also how many steps apart the notes are
        (`distance`, up to 12), how many shortest paths were left out, and a path of typed
        relations only (`typed_path`) when none of `paths` is one. No path: neither links to
        anything in reach."""
        x = relationship_feature.explain_path(g, s, resolve(a).path, resolve(b).path, hops)
        return explanation(x, cfg.max_paths)

    @tool
    def orphans(
        include_empty: Annotated[bool, Field(description="Also list notes with no text yet")] = False,
        type: TypeArg = None,
        subtype: SubtypeArg = None,
        limit: Limit = None,
        offset: Offset = 0,
    ) -> Page[OrphanRow]:
        """Notes with text that nothing connects: no edge in either direction. Empty notes (no
        text yet) are left out unless `include_empty` is true; `type` and `subtype` keep one
        kind of note, and `total` counts only those."""
        rows = orphans_feature.orphans(g, include_empty, type, subtype)
        return page([OrphanRow(**r) for r in rows], limit, offset, cfg)

    @tool
    def hub_notes(type: TypeArg = None, subtype: SubtypeArg = None, limit: Limit = None) -> Hubs:
        """The most central notes by PageRank over the links, with their in-links and how many
        notes reach them within 2 and 3 links. With `type` or `subtype`, the most central notes
        of that kind, still ranked against every note in the vault: `rank` is the vault-wide
        rank, not the position in this list, so a filtered list can start at rank 45 and skip
        numbers. Read a high rank as "this kind of note is not central in the vault". `error`
        says why when it can't run."""
        return hubs_feature.hub_notes(g, limit_of(limit, cfg), type, subtype)

    # --- Topics ---

    @tool
    def topics() -> TopicTable:
        """The topics the links form: groups of notes that link to each other more than to the
        rest of the vault. A table to start exploring from, largest first; each row gives the
        topic's size, how many subtopics it has, its notes per type, its linked note pairs
        inside and to the outside, and how many other topics it links to. `label` is the title
        of its most linked Evergreen or Reference note, not a summary: don't describe a topic
        from it. `notes` counts the vault's notes: in a topic, in a group too small to be one,
        or with no links. For notes about a subject, use `semantic_search`; for the notes that
        connect topics, `bridge_notes`."""
        return topic_map_feature.topic_table(rt)

    @tool
    def note_topic(note: NoteArg) -> NoteTopicInfo:
        """Where a note sits among the topics the links form, and which other topics it
        connects. Use it with `note_compass` to understand a note. `topic` is a row of `topics`,
        null when the note has no links or is in a group too small to be one. `subtopic` is the
        smaller group inside it, null when the topic isn't split (`topic.subtopics` is 0) or the
        note is in none. `links_inside` / `links_outside`: how many notes it is linked with in
        its topic and outside it. `bridge`, null when it links into no other topic, has
        `connects`, the other topics and the notes it links there, and its `rank`, `kind`,
        `paths`, and `spread`, which `bridge_notes` explains."""
        ref = resolve(note)
        found = note_topic_feature.note_topic(rt, ref.path)
        if found is None:
            raise NoNote(f"no note at {ref.path}")
        return found

    @tool
    def bridge_notes(
        kind: Annotated[BridgeKind | None, Field(description="Only bridge notes of this kind")] = None,
        topic: TopicArg = None,
        type: TypeArg = None,
        subtype: SubtypeArg = None,
        limit: Limit = None,
        offset: Offset = 0,
    ) -> BridgePage:
        """Notes linked to a note of another topic, those that most routes pass through first.
        `paths`: the share of shortest routes between other notes that pass through it.
        `spread`: how evenly its links are shared between topics, 0 when all are in one. `kind`
        says which of the two is high (at or above `cutoffs`): Key connector (both), Main exit
        (paths), Possible connection (spread), Local note (neither). `connects`: the other
        topics, and the notes it links there. `rank` is vault-wide, also when filtered. For one
        note, use `note_topic`; for the most central notes overall, `hub_notes`."""
        found = bridge_feature.cached_bridge_notes(rt)
        if found.error:
            raise NoTopics(found.error)
        key = None
        if topic is not None:
            key = topic_map_feature.topic_of(cached_topic_clusters(rt), resolve(topic).path, s.topics.min_size).key
        p = page(bridge_feature.filter_bridge_notes(found, type, subtype, kind, key), limit, offset, cfg)
        return BridgePage(items=[bridge_row(b) for b in p.items], total=p.total, offset=p.offset, has_more=p.has_more,
                          cutoffs=found.cutoffs, ranked=found.ranked)

    # --- Search by meaning ---

    @tool
    def semantic_search(
        query: Annotated[str, Field(min_length=1, description="What to look for, in Vietnamese or English")],
        type: TypeArg = None,
        subtype: SubtypeArg = None,
        limit: Annotated[int | None, Field(ge=1, description="Notes to return; default 10")] = None,
    ) -> SearchResults:
        """Search the vault by meaning: the best passage of each of the notes closest to the
        query, with its heading and an excerpt. Finds notes that say the same thing in other
        words or in the other language; for the notes related to a note, search for its title
        or main idea. An excerpt is only the start of the passage (`cut` says when it goes on),
        so read the notes you use through the Obsidian MCP server by their `path` before
        quoting or summarising them. `type` and `subtype` search only that kind of note, and
        still return `limit` of them when there are enough. The first search loads the model
        (about 5 s). For exact words, use the Obsidian server's search."""
        if not ml.has_index(g):
            raise ml.NoIndex(NO_INDEX)
        hits = []
        for h in rt.search_chunks(query, limit_of(limit, cfg, 10), type, subtype):
            text, was_cut = cut(h.text, cfg.excerpt_chars)
            hits.append(SearchHit(path=h.path, title=note_title(h.path), heading_path=h.heading_path,
                                  excerpt=text, cut=was_cut, score=h.score))
        return SearchResults(query=query, hits=hits)

    @tool
    def extraction_coverage(
        note: NoteArg,
        state: Annotated[State | None, Field(description="Only the blocks in this state; every block when left out")] = None,
    ) -> Blocks:
        """Each block of a Literature note (a top-level bullet with its sub-bullets, or a
        paragraph, from its Content), with the Evergreen notes it links and those closest to it
        in meaning (`matches`: path, score, `linked`). A score is the cosine similarity between
        the block and the note's closest passage. The result gives the two thresholds it was
        judged by: `min_score`, at or above which an unlinked note makes the block `similar`,
        and `min_match_score`, below which an unlinked note is left out of `matches` (linked ones
        are always listed). So a match scoring between the two is related to the block but
        doesn't cover it. A block's `state`: `linked` (it links an Evergreen note), `similar` (an
        unlinked one scores `min_score` or more), `new` (nothing that close: a candidate for a
        new Evergreen note, though it may list matches below `min_score`), or `short` (too few
        words to match; no matches listed). `counts` gives the blocks per state; `state="new"`
        returns only the blocks no Evergreen note covers yet. Use it to decide, block by block,
        whether to add a link, extend an Evergreen note, or write a new one. Block texts are
        excerpts: read the notes through the Obsidian MCP server before writing anything."""
        ref = resolve(note)
        found = reading_gap_feature.note_blocks(g, s, ref.path)
        blocks = [
            BlockRow(block=b.block, heading_path=b.heading_path, text=cut(b.text, cfg.excerpt_chars)[0],
                     state=b.state, unresolved=b.unresolved,
                     matches=[BlockNote(path=m.path, label=m.label, score=m.score, linked=m.linked)
                              for m in b.matches])
            for b in found.blocks if state is None or b.state == state
        ]
        return Blocks(note=ref, applies=found.applies, min_score=found.min_score,
                      min_match_score=found.min_match_score, counts=found.counts, blocks=blocks,
                      excerpt_chars=cfg.excerpt_chars)

    return server


def url(port: int) -> str:
    return f"http://{HOST}:{port}{PATH}"


def http_app(rt: Runtime, port: int):
    """The server as a Streamable HTTP app at /mcp. Only this server's own Host is accepted,
    against DNS rebinding, and no browser Origin: chat applications send none."""
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=[f"{HOST}:{port}", f"localhost:{port}"], allowed_origins=[],
    )
    cfg = rt.settings.mcp
    return build_server(rt).streamable_http_app(
        streamable_http_path=PATH, transport_security=security, host=HOST,
        max_sessions=cfg.max_sessions, session_idle_timeout=cfg.session_idle_minutes * 60,
    )


def http_config(rt: Runtime, port: int):
    """How `make serve-mcp` runs the app. On Ctrl-C or `kill`, connections still open after
    SHUTDOWN_SECONDS are closed: a stalled client would otherwise keep the server running."""
    import uvicorn

    return uvicorn.Config(http_app(rt, port), host=HOST, port=port, log_level="warning",
                          timeout_graceful_shutdown=SHUTDOWN_SECONDS)


def run(http: bool = False, port: int | None = None) -> None:
    """Serve until stopped (HTTP) or until the client closes the connection (stdio). Over stdio,
    stdout carries the protocol, so logs go to stderr either way."""
    from vaultgraph.config import load_settings
    from vaultgraph.runtime import read_only_client

    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    settings = load_settings()
    rt = Runtime(settings=settings, client=read_only_client(settings))
    log.info("vaultgraph MCP server: vault %s, Neo4j %s", settings.vault.path, settings.neo4j.uri)
    try:
        if http:
            import uvicorn

            port = port or settings.mcp.port
            log.info("serving on %s", url(port))
            uvicorn.Server(http_config(rt, port)).run()
        else:
            build_server(rt).run("stdio")
    finally:
        rt.close()
        rt.client.close()
