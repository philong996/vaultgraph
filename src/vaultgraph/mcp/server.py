"""`vaultgraph mcp`: a read-only MCP server for chat applications, over HTTP on
127.0.0.1 (`--http`, `make serve-mcp`) or over stdio.

It gives an agent what the graph and the chunk vectors know and Obsidian doesn't:
typed edges, graph health, the knowledge features, search by meaning, missing-link
suggestions, and the paths between two notes. Reading, listing, and searching notes
by words is left to an Obsidian MCP server, which the agent runs beside this one.

Each tool resolves its note arguments, calls one feature function, and pages or cuts
the result to fit a chat context: list tools take `limit` and `offset` and say how
many rows they left out; chunk texts are cut to `mcp.excerpt_chars`.
"""

import functools
import logging
import sys
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Generic, Literal, TypeVar

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from neo4j.exceptions import AuthError, ServiceUnavailable, SessionExpired
from pydantic import BaseModel, Field, ValidationError

from vaultgraph.config import PATH_QUERY_HOPS, McpConfig, Settings
from vaultgraph.graph import store
from vaultgraph.embedding.embedder import EmbedError
from vaultgraph.features import compass as compass_feature
from vaultgraph.features import edges as edges_feature
from vaultgraph.features import find as find_feature
from vaultgraph.features import graph_health as health_feature
from vaultgraph.features import hierarchy as hierarchy_feature
from vaultgraph.features import hubs as hubs_feature
from vaultgraph.features import inference as inference_feature
from vaultgraph.features import missing_links as ml
from vaultgraph.features import most_wanted as most_wanted_feature
from vaultgraph.features import neighbourhood as neighbourhood_feature
from vaultgraph.features import note as note_feature
from vaultgraph.features import open_questions as open_questions_feature
from vaultgraph.features import orphans as orphans_feature
from vaultgraph.features import reading_gap as reading_gap_feature
from vaultgraph.features import relationship as relationship_feature
from vaultgraph.features import search as search_feature
from vaultgraph.features.common import NoteRef
from vaultgraph.features.compass import Compass
from vaultgraph.features.edges import EdgeRow
from vaultgraph.features.graph_health import EdgeCount, LabelCount, SubtypeCount
from vaultgraph.features.hierarchy import HierarchyFocus
from vaultgraph.features.hubs import Hubs
from vaultgraph.features.inference import Rule
from vaultgraph.features.missing_links import ChunkPair, ChunkText, MissingLink, PairDetail, SimilarNote
from vaultgraph.features.most_wanted import MostWantedRow
from vaultgraph.features.neighbourhood import Neighbourhood
from vaultgraph.features.note import NoteEdges
from vaultgraph.features.open_questions import OpenQuestionRow
from vaultgraph.features.orphans import OrphanRow
from vaultgraph.features.reading_gap import NoteBlocks, ReadingGapRow
from vaultgraph.features.relationship import PathExplanation
from vaultgraph.runtime import Runtime
from vaultgraph.text import note_title

log = logging.getLogger("vaultgraph.mcp")

HOST = "127.0.0.1"
PATH = "/mcp"
SHUTDOWN_SECONDS = 3  # the longest open connections may delay stopping the HTTP server

T = TypeVar("T")

INSTRUCTIONS = """\
The graph and the meaning-search index of one Obsidian vault, read-only. The notes are in \
Vietnamese and English: search in the language of the notes you want, or in both.

Notes are Evergreen (the author's own ideas: concept, argument, question, ...), Literature \
(books, articles, courses read), Reference (people, organisations, places, events), and \
Artifact notes. Typed relations such as belong-to, instance-of, or lead-to are written \
in the notes as (relation:: [[Note]]); every other link is a plain link.

`note_compass` tells how a note relates to the notes around it, by what each relation \
means; `note_edges` lists every edge by type.

Start with `overview`. Every tool that takes a note accepts its vault path or its title, \
with or without accents, in any case. Results give each note's vault path; a note's title \
is its file name without .md, so cite it as [[title]]. This server doesn't read notes: \
read a note's text and frontmatter, or search by exact words, through the Obsidian MCP \
server, by the path given here. Passages from the chunk index (search, similar_notes, \
compare_notes, extraction_coverage) are excerpts, the start of a passage cut to a few hundred characters: \
before quoting or summarising what a note says, read the whole note through the Obsidian \
server. List tools return `limit` rows from `offset`, with `total` and `has_more`.
"""

NEO4J_DOWN = "Neo4j is not reachable at {uri}: start it with `make up`."
NO_INDEX = "No chunk index yet: run `vaultgraph embed`."
NO_MODEL = "The embedding model isn't installed in this environment: start the server with `--extra embed`."

class NoNote(LookupError):
    """A resolved note is gone by the time it is read."""


NOT_FOUND = (find_feature.NoteNotFound, find_feature.AmbiguousNote, ml.NotFound, relationship_feature.NotFound, NoNote)

NoteArg = Annotated[str, Field(description="The note's vault path (Folder/Title.md) or its title, any case, accents optional")]
Limit = Annotated[int | None, Field(ge=1, description="Rows to return; default and maximum in the server's settings")]
Offset = Annotated[int, Field(ge=0, description="Rows to skip, to read the next page")]


# --- Records only the MCP server returns ------------------------------------------


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int  # rows in all
    offset: int
    has_more: bool  # rows left after these: call again with offset + len(items)


class CheckResult(BaseModel):
    name: str
    title: str
    passed: bool
    failing: int  # rows that fail it; the web app's Graph health lists them


class Overview(BaseModel):
    last_synced_at: datetime | None
    notes: int
    empty_notes: int
    edges: int  # note-to-note edges of every type
    unresolved_targets: int  # distinct link targets with no note
    by_label: list[LabelCount]
    by_subtype: list[SubtypeCount]
    edges_by_type: list[EdgeCount]
    checks: list[CheckResult]
    duplicate_titles: int
    chunk_index: bool  # whether search, similar_notes, suggest_links, compare_notes can run
    chunks: int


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


class SimilarNotes(BaseModel):
    note: NoteRef
    notes: list[SimilarNote]  # nearest first; `linked` says whether an edge already joins them


class Comparison(PairDetail):
    chunk_pairs_total: int  # chunk pairs scored; `chunk_pairs` holds the best of them
    excerpt_chars: int = Field(description="Passages longer than this are cut, ending in \"…\": read the "
                                           "notes through the Obsidian MCP server for their full text")


class Blocks(NoteBlocks):
    note: NoteRef
    excerpt_chars: int = Field(description="Block texts longer than this are cut, ending in \"…\": read the "
                                           "notes through the Obsidian MCP server for their full text")


class Rules(BaseModel):
    rules: list[Rule]


# --- Presentation helpers ----------------------------------------------------------


def limit_of(limit: int | None, cfg: McpConfig, default: int | None = None) -> int:
    return min(limit or default or cfg.default_limit, cfg.max_limit)


def page(rows: list[T], limit: int | None, offset: int, cfg: McpConfig) -> Page[T]:
    n = limit_of(limit, cfg)
    items = rows[offset:offset + n]
    return Page(items=items, total=len(rows), offset=offset, has_more=offset + len(items) < len(rows))


def cut(text: str, chars: int) -> tuple[str, bool]:
    """`text` cut to about `chars` characters at a word boundary, ending in "…"; and whether it was cut."""
    text = text.strip()
    if len(text) <= chars:
        return text, False
    head = text[:chars]
    return (head.rsplit(None, 1)[0] if " " in head else head) + "…", True


def message(e: Exception, settings: Settings) -> str | None:
    """What the agent is told for a failure it can act on; None for a bug."""
    if isinstance(e, (ServiceUnavailable, SessionExpired, AuthError)):
        return NEO4J_DOWN.format(uri=settings.neo4j.uri)
    if isinstance(e, (ml.NoIndex, search_feature.NoIndex)):
        return NO_INDEX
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
        return server.tool()(safe(fn))

    def resolve(ref: str) -> NoteRef:
        return find_feature.resolve_note(g, ref)

    # --- The graph ---

    @tool
    def overview() -> Overview:
        """Start here: how many notes of each type and subtype, edges by relation, the graph's
        health checks, when it was last synced, and whether the chunk index for search by
        meaning exists. To see a knowledge feature, call its tool: the list tools also give their
        `total`."""
        h = health_feature.report(g, s)
        index = ml.has_index(g)
        return Overview(
            **h.model_dump(include={"last_synced_at", "notes", "empty_notes", "edges", "unresolved_targets",
                                    "by_label", "by_subtype", "edges_by_type"}),
            checks=[CheckResult(name=c.name, title=c.title, passed=c.passed, failing=len(c.rows)) for c in h.checks],
            duplicate_titles=len(h.duplicate_titles),
            chunk_index=index,
            chunks=store.chunk_count(g),
        )

    @tool
    def note_edges(note: NoteArg) -> NoteEdges:
        """A note's edges out and in, grouped by relation (typed relations and frontmatter edges
        first, plain LINKS_TO last, with how often each link is written), its links to notes that
        don't exist, and how many chunks it has. Read the note itself through the Obsidian server."""
        ref = resolve(note)
        found = note_feature.note_edges(g, ref.path)
        if found is None:
            raise NoNote(f"no note at {ref.path}")
        return found

    @tool
    def note_compass(note: NoteArg) -> Compass:
        """How a note relates to the notes around it, by what its typed relations mean.
        `north`: more general ideas (what it belongs to, explains, exemplifies, contributes to,
        comes from) and what it follows from. `south`: more specific ideas (its members, parts,
        examples) and what it leads to, raises, or depends on. `west`: notes alike (similar,
        analogous, supporting). `east`: contrasts (opposite, competing). In each row, `label`
        reads from this note; `direction` is `out` when this note wrote the relation, `in` when
        the other note did, `both` for a relation that reads the same either way. A side with no
        rows carries the `questions` it would answer. `links_out` / `links_in` are plain links
        with no relation yet, `other` the frontmatter edges, `unresolved` links to notes that
        don't exist. Every note carries its label and subtype."""
        ref = resolve(note)
        found = compass_feature.compass(g, s, ref.path)
        if found is None:
            raise NoNote(f"no note at {ref.path}")
        return found

    @tool
    def neighbourhood(
        note: NoteArg,
        hops: Annotated[int, Field(ge=1, le=2, description="1: the notes joined to it; 2: and theirs")] = 1,
        limit: Annotated[int | None, Field(ge=2, description="The most notes returned, the note itself included")] = None,
    ) -> Neighbourhood:
        """The notes within one or two edges of a note, and every edge among them. When a ring
        doesn't fit in `limit`, the notes with the most edges into it are kept and `truncated` is true."""
        ref = resolve(note)
        found = neighbourhood_feature.neighbourhood(g, ref.path, hops, limit_of(limit, cfg))
        if found is None:
            raise NoNote(f"no note at {ref.path}")
        return found

    @tool
    def list_edges(
        note: Annotated[str | None, Field(description="Only edges from or to this note (path or title)")] = None,
        relation: Annotated[str | None, Field(description="Only this relation, e.g. belong-to, links-to, authored-by")] = None,
        kind: Annotated[Literal["link", "relation", "frontmatter"] | None,
                        Field(description="link: plain links; relation: typed relations; frontmatter: frontmatter fields")] = None,
        limit: Limit = None,
        offset: Offset = 0,
    ) -> Page[EdgeRow]:
        """Note-to-note edges with their evidence: the line a typed relation is written on, the
        sections a link is in, or the frontmatter field. Ordered by relation, source, target."""
        path = resolve(note).path if note else None
        return page(edges_feature.edge_list(g, s, note=path, type=relation, kind=kind), limit, offset, cfg)

    # --- The knowledge features ---

    @tool
    def most_wanted(limit: Limit = None, offset: Offset = 0) -> Page[MostWantedRow]:
        """Notes the vault links to but that don't exist yet, most linked first: candidates to
        write next. Each row gives how many notes link to it and up to a few of those notes."""
        rows = [MostWantedRow(**r) for r in most_wanted_feature.most_wanted(g)]
        for r in rows:
            r.sources = r.sources[:cfg.sources_per_row]
        return page(rows, limit, offset, cfg)

    @tool
    def orphans(
        include_empty: Annotated[bool, Field(description="Include notes with no text yet")] = True,
        limit: Limit = None,
        offset: Offset = 0,
    ) -> Page[OrphanRow]:
        """Notes with no edge in either direction: nothing links to them and they link to nothing."""
        return page([OrphanRow(**r) for r in orphans_feature.orphans(g, include_empty)], limit, offset, cfg)

    @tool
    def reading_gap(limit: Limit = None, offset: Offset = 0) -> Page[ReadingGapRow]:
        """Literature notes (books, articles, courses) not yet turned into any Evergreen note,
        and every Literature note with blocks to review (`blocks`, of which `linked_blocks`
        already link an Evergreen note); `empty` ones have no text yet. `extraction_coverage` shows
        one note's blocks."""
        return page([ReadingGapRow(**r) for r in reading_gap_feature.reading_gap(g, s)], limit, offset, cfg)

    @tool
    def open_questions(limit: Limit = None, offset: Offset = 0) -> Page[OpenQuestionRow]:
        """Question notes still open, with how many links and words each has."""
        return page([OpenQuestionRow(**r) for r in open_questions_feature.open_questions(g)], limit, offset, cfg)

    @tool
    def hub_notes(limit: Limit = None) -> Hubs:
        """The most central notes by PageRank over the links, with their in-links and how many
        notes reach them within 2 and 3 links. `error` says why when it can't run."""
        return hubs_feature.hub_notes(g, limit_of(limit, cfg))

    @tool
    def hierarchy(
        note: NoteArg,
        root: Annotated[str | None, Field(description="The root of the tree to show (a path); the largest tree when left out")] = None,
        down: Annotated[int, Field(ge=1, le=hierarchy_feature.MAX_DEPTH, description="Levels below the note to list")] = 2,
    ) -> HierarchyFocus:
        """Where a note sits in the trees of belong-to, instance-of, and contribute-to relations
        (child -> parent). `paths`: every path from a root down to the note, one per tree, more
        when it has two parents in a tree, the largest tree first; each with the note's level,
        the tree's size and depth, the ancestors (root first) with their siblings, and the note's
        own parent relation and siblings. `selected` is the index of the path to `root`. `below`:
        the notes under it, `down` levels deep, `truncated` where more lie deeper. `size` counts
        every note below it; `relations_below` counts the edges below it by relation. `cycles`:
        cycles that hold the note. A note in no tree has no paths."""
        ref = resolve(note)
        root_path = resolve(root).path if root else None
        found = hierarchy_feature.hierarchy_focus(g, s, ref.path, root_path, down)
        if found is None:
            raise NoNote(f"no note at {ref.path}")
        return found

    @tool
    def rule_candidates() -> Rules:
        """Relations that follow from the ones written but aren't written yet (A belong-to B and
        B belong-to C, so A belong-to C; causes that chain), each with the line to paste into note A."""
        return Rules(rules=inference_feature.rules(g))

    # --- Search and suggestions ---

    @tool
    def search(
        query: Annotated[str, Field(min_length=1, description="What to look for, in Vietnamese or English")],
        limit: Annotated[int | None, Field(ge=1, description="Notes to return; default 10")] = None,
    ) -> SearchResults:
        """Search the vault by meaning: the best passage of each of the notes closest to the
        query, with its heading and an excerpt. Finds notes that say the same thing in other
        words or in the other language. An excerpt is only the start of the passage (`cut` says
        when it goes on), so read the notes you use through the Obsidian MCP server by their
        `path` before quoting or summarising them. The first search loads the model (about 5 s).
        For exact words, use the Obsidian server's search."""
        if not ml.has_index(g):
            raise ml.NoIndex(NO_INDEX)
        hits = []
        for h in rt.search_chunks(query, limit_of(limit, cfg, 10)):
            text, was_cut = cut(h.text, cfg.excerpt_chars)
            hits.append(SearchHit(path=h.path, title=note_title(h.path), heading_path=h.heading_path,
                                  excerpt=text, cut=was_cut, score=h.score))
        return SearchResults(query=query, hits=hits)

    @tool
    def similar_notes(note: NoteArg, limit: Annotated[int | None, Field(ge=1, description="Notes to return")] = None) -> SimilarNotes:
        """The notes closest in meaning to a note, linked to it or not, each with the two
        passages behind the score (excerpts: read the notes through the Obsidian MCP server for
        their full text). A note without text has none."""
        ref = resolve(note)
        found = ml.similar_notes(g, s, ref.path, min(limit, cfg.max_limit) if limit else None)
        return SimilarNotes(note=ref, notes=found)

    @tool
    def extraction_coverage(note: NoteArg) -> Blocks:
        """Each block of a Literature note (a top-level bullet with its sub-bullets, or a
        paragraph, from its Content) with the Evergreen notes it links and those closest to
        it (only those scoring `min_match_score` or more): `linked` (the block links one), `similar` (an unlinked one scores `min_score` or more), `new`
        (nothing close: a candidate for a new Evergreen note), or `short` (too few words to
        match). Use it to decide, block by block, whether to add a link, extend an existing
        Evergreen note, or write a new one. Texts are excerpts: read the notes through the
        Obsidian MCP server before writing anything."""
        ref = resolve(note)
        found = reading_gap_feature.note_blocks(g, s, ref.path)
        blocks = [b.model_copy(update={"text": cut(b.text, cfg.excerpt_chars)[0]}) for b in found.blocks]
        return Blocks(**found.model_dump(exclude={"blocks"}), blocks=blocks, note=ref, excerpt_chars=cfg.excerpt_chars)

    @tool
    def suggest_links(
        note: Annotated[str | None, Field(description="Only the pairs that hold this note")] = None,
        include_duplicates: Annotated[bool, Field(description="Include pairs so close they may be the same note twice")] = False,
        limit: Limit = None,
        offset: Offset = 0,
    ) -> Page[MissingLink]:
        """Pairs of notes close in meaning with no edge between them: links worth writing, best
        first, with the headings behind each score. `rank` is the pair's place among all pairs.
        Use compare_notes to see why a pair is close."""
        path = resolve(note).path if note else None
        return page(ml.missing_link_pairs(rt, path, include_duplicates), limit, offset, cfg)

    @tool
    def compare_notes(
        a: NoteArg,
        b: NoteArg,
        limit: Annotated[int | None, Field(ge=1, description="Chunk pairs to return; default 5")] = None,
    ) -> Comparison:
        """Why two notes are close in meaning: their best-matching passages (excerpts) with
        scores, whether they are already linked, the notes linked to both, and the [[link]] to
        paste into each. The passages are cut to a few hundred characters: read both notes
        through the Obsidian MCP server before judging whether they should link."""
        ra, rb = resolve(a), resolve(b)
        d = ml.pair_detail(g, s, ra.path, rb.path)

        def short(c: ChunkText) -> ChunkText:
            return c.model_copy(update={"text": cut(c.text, cfg.excerpt_chars)[0]})

        best = [ChunkPair(score=p.score, a=short(p.a), b=short(p.b)) for p in d.chunk_pairs[:limit_of(limit, cfg, 5)]]
        return Comparison(**d.model_dump(exclude={"chunk_pairs"}), chunk_pairs=best,
                          chunk_pairs_total=len(d.chunk_pairs), excerpt_chars=cfg.excerpt_chars)

    # --- Relations between notes ---

    @tool
    def explain_path(
        a: NoteArg,
        b: NoteArg,
        hops: Annotated[int | None, Field(ge=1, le=PATH_QUERY_HOPS,
                                          description="Longest path to show; default from the server's settings")] = None,
    ) -> PathExplanation:
        """How two notes are connected: the shortest paths between them over every edge in either
        direction, paths with more typed relations first, each step with the relation and the line
        or section it is written in. Also how many steps apart they are (up to 12), and a path of
        typed relations only when there is one. No path: neither links to anything in reach."""
        return relationship_feature.explain_path(g, s, resolve(a).path, resolve(b).path, hops)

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
