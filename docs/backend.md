# Backend: API and MCP server

The two servers over the feature functions: the HTTP JSON API that the web app calls, and the MCP server that chat applications call. Both only read. The feature functions they wrap, and the principles they follow, are in `architecture.md`; the web app is in `frontend.md` and `ui-design.md`.

## Shared by both servers
- **A `Runtime`** (`src/vaultgraph/runtime.py`) holds what a server keeps for its life: the settings, one read-only Neo4j client with short timeouts, the embedder, and the caches (the all-pairs pass behind missing links, and the block evaluation), keyed by a graph stamp so a `sync` or `embed` shows on the next request.
- **Nothing is computed at start-up**, and a Neo4j that is down doesn't stop the start.
- **Read-only.** The client runs every query in a read transaction, so a write fails instead of happening. GDS's in-memory projection for hubs is allowed there.
- **Local only.** Both listen on `127.0.0.1` and refuse a `Host` header other than their own, against DNS rebinding. Neither has authentication, so neither is exposed to a network.

| Resource | Lifetime | Notes |
| --- | --- | --- |
| Neo4j driver (`GraphClient`) | Process; opened in the lifespan | Thread-safe. A failed connection at startup doesn't stop the server. |
| Embedder | Created on the first search by meaning; dropped after `embedding.unload_idle_minutes` (default 10) with no search, and created again by the next one | Each server loads its own copy (about 2–3 GB on MPS). Unloading empties torch's GPU cache, so the memory goes back to the system. A search and the unload take the same lock, so the model is loaded once and never dropped under a search. `0` keeps it loaded. Needs the `embed` extra. |
| GDS projections | Per request, always dropped in `finally` | As `features/hubs.py` does today. |

## API

`src/vaultgraph/api/`, started by `vaultgraph serve` (`make serve-api`) on `http://127.0.0.1:<api.port>/api/` (default `8765`), with Swagger UI at `/docs`.

### Rules
1. **No feature logic in routes.** A route parses parameters, calls one feature function, and returns its result as a response model.
2. **Read-only.** Every endpoint is a `GET`; nothing changes state.
3. **The API never runs the pipeline.** It can't start a `sync` or an `embed`; it reports when they last ran. What it computes on read (hub notes, missing links) writes nothing.
4. **Paths in data.** The API returns vault-relative paths; how notes are named on screen is the web app's concern.
5. **One schema, both sides.** Pydantic response models define the OpenAPI schema; the web app's TypeScript types are generated from it and committed. A changed field without regenerated types fails a test.
6. **It serves no HTML.** The web app runs on its own server and calls the API directly. CORS allows only the origins in `api.cors_origins` (the web app's server), and only `GET`; error responses carry the CORS headers too, so the app can show their messages.

### Layout
```
src/vaultgraph/api/
├── app.py         # create_app(settings): lifespan (Runtime), Host check, CORS, error handlers, routers
├── deps.py        # the routes reach the Runtime through the request
├── server.py      # the app uvicorn runs for `vaultgraph serve`
├── models.py      # response models (split into models/ when it grows)
├── openapi.py     # `python -m vaultgraph.api.openapi` prints the schema for web/
└── routes/        # one router per feature, named as its module in features/, mounted under /api
    ├── health.py         # system status (not a feature)
    ├── graph_health.py, most_wanted.py, orphans.py, open_questions.py
    ├── reading_gap.py    # the reading gap, a note's blocks and their evaluation
    ├── hubs.py, hierarchy.py, inference.py, relationship.py
    ├── missing_links.py  # similar notes, missing links, recall
    ├── search.py
    └── note.py, compass.py, neighbourhood.py, find.py, edges.py
```

FastAPI runs on uvicorn. FastAPI runs plain `def` routes in a thread pool, so a slow query or a model load doesn't block other requests. Routes stay `def` (not `async def`) because the Neo4j driver and the embedder are synchronous.

### Endpoint conventions
- **Paths** are nouns under `/api/`: `/api/knowledge/orphans`, `/api/note/similar`, `/api/suggestions/missing-links`.
- **A note is named by a query parameter**, `?path=<vault path>`, never a URL segment, because vault paths contain `/`, spaces, and Vietnamese characters.
- **Lists** come back whole when they stay under about a thousand rows (every list in the vault today). Suggested links (about 3300 rows) also come back whole, so the browser can filter and count them.
- **Optional features** return their result with an `error` field set where the cause is expected (hub notes without GDS: `{rows: [], error: "GDS is not installed in this Neo4j"}`), and an HTTP error where it isn't.
- **Status codes:** `400` for a rejected `Host`; `404` for an unknown note; `409` for a route that needs the vector index before `embed` has built it; `422` for bad parameters; `503` with a message when a dependency is unavailable (Neo4j, the model, the index). `/api/health` answers even when Neo4j is down; every other endpoint then answers `503` within seconds (short driver timeouts).
- **Errors** have one shape everywhere: `{"detail": "<message a person can act on>"}`, e.g. "no chunk_embedding index yet: run `vaultgraph embed` first".

### Response models
Each feature's records are Pydantic models that live beside the feature functions; `api/models.py` re-exports them for the routes and the OpenAPI schema, and the MCP server returns the same ones. Some knowledge features still return `dict` rows that the models validate; moving a feature to typed records is done when that feature is next touched. The hierarchy (sizes, depths, a note's paths to each root), graph health, and the cached missing links are built in their feature modules, so a route only calls a function.

Shared shapes:

| Model | Fields | Used in |
| --- | --- | --- |
| `NoteRef` | `path`, `title`, `label`, `subtype` | lists that name a note |
| `EdgeGroup` | `type`, `notes: [{path, title, label, subtype, count}]` | a note's edges in and out |
| `Compass` | the note's `path`, `title`, `label`, `subtype`; `north`, `south`, `west`, `east`, each a `CompassSide` (`name`, `rows: [{relation, direction, label, notes}]`, `questions` when it has no rows); `links_out`, `links_in`, `other`, `unresolved` | the note page's compass, `note_compass` |
| `Neighbourhood` | `center`, `nodes: [NoteRef + ring]`, `edges: [{source, type, target}]`, `truncated` | the neighbourhood graph, in the API and the MCP server |
| `ChunkHit` | `path`, `uid`, `heading_path`, `text`, `score` | search, by meaning and by words |

### Endpoints
| Area | Covers | Phase |
| --- | --- | --- |
| Health | System status: whether Neo4j and GDS are reachable, the vault path, the last sync, which optional data exists | UI |
| Graph health | Counts by label, subtype, and edge type, the four checks, duplicate titles | UI |
| Knowledge | One read endpoint per feature function, under `/api/knowledge/` (most-wanted, orphans, reading gap, open questions, hubs, hierarchy, rule candidates), with that function's parameters as query parameters | UI |
| Hierarchy | `GET /api/knowledge/hierarchy` → `HierarchyIndex`: one row per tree (root, relations, size, depth, last change) and the cycles. `GET /api/knowledge/hierarchy/focus?path=&root=&down=` → `HierarchyFocus`: every path from a root to the note (each with its ancestors and their siblings, and the note's siblings), the one to `root` selected (else the largest tree), the notes below it `down` levels deep (every level when left out), `truncated` where more lie deeper; `404` for an unknown note. `GET /api/knowledge/hierarchy/search?q=&limit=` → `HierarchyHit[]`: notes by title, an exact match first, then notes in a tree, each with its trees, size, and default root and level | UI |
| Notes and edges | One note with its edges, its compass (`GET /api/note/compass?path=`), its neighbourhood, find notes by title, every note (`/api/notes/all`), every edge (`/api/edges/all`) | UI |
| Search | Vector and full-text search over chunks | 4 |
| Paths | `GET /api/path?a=&b=&hops=` → `PathExplanation`: the distance (up to `paths.search_hops`), the shortest paths over every edge up to `hops` (default `paths.max_hops`), typed-richest first, at most `paths.max_paths` with the rest counted, a typed-only path when it isn't among them, and whether each end has links; each step lists its edges with their direction and evidence | 3 |
| Missing links | `GET /api/note/similar?path=`; `GET /api/suggestions/missing-links`, the whole list; one pair in full as `GET /api/suggestions/pair?a=&b=` (every chunk of A against every chunk of B; the notes linked to both, each with its links to A and B as written, a typed link shown once rather than with its `LINKS_TO`); recall@k as `GET /api/eval/missing-links`. All `409` before `embed`; the list and the evaluation are cached until a sync or embed changes the graph | 4 |
| Blocks | `GET /api/note/blocks?path=` → `NoteBlocks`: each block of the note with its state, the `blocks.to` notes it links, and up to `blocks.matches` others scoring `blocks.min_match_score` or more, `applies` false for a note of another entity; `GET /api/eval/blocks` → `BlocksEval`: on blocks linked to one note, that note's rank among the nearest (recall@1, @3), the linked and best-other score spreads, how many unlinked blocks are similar at `min_score`. Both `409` before `embed`; the evaluation is cached. `reading-gap` rows carry `blocks` and `linked_blocks` | 4 |
Exact parameters and response shapes are in the OpenAPI schema (`/docs`, or `web/openapi.json`).

### Long-running requests
Most requests finish in well under a second on this vault. The exception is a **vector search that finds the model unloaded** (the first one, or the first after `embedding.unload_idle_minutes` without a search), which loads it (a few seconds): it is a normal request, and the app shows a loading message after one second.
No job queue: anything slower than an answer (re-embedding) stays a CLI command.

## MCP server

`src/vaultgraph/mcp/server.py`, with the official Python MCP SDK (`mcp`). `make serve-mcp` (`vaultgraph mcp --http`) serves it at `http://127.0.0.1:<mcp.port>/mcp` for every chat session, so the embedding model and the cache are shared; `vaultgraph mcp` alone talks over stdio to a chat application that starts it. `README.md` has the setup.

- **Beside an Obsidian MCP server, not in place of one.** Reading a note, its frontmatter, listing notes, and search by words are the Obsidian server's job; this server has no tool for them. Its results give each note's vault path, which the agent passes to the Obsidian server.
- **Each tool** resolves its note arguments (`resolve_note`: a path or a title, accents optional), calls one feature function, and cuts the result to fit a chat context. List tools take `limit` (`mcp.default_limit`, at most `mcp.max_limit`) and `offset`, and return `items`, `total`, `offset`, and `has_more`. Chunk texts are cut to `mcp.excerpt_chars`.
- **Read-only, always:** it writes neither to Neo4j nor to the vault.
- **Sessions** (HTTP only): a client over `mcp.max_sessions` is refused until a session ends; a session idle for `mcp.session_idle_minutes` is closed.
- **Errors** are tool errors that say what to do: start Neo4j, run `vaultgraph embed`, start the server with `--extra embed`, or which notes a title could mean. Logs go to stderr; stdout carries the protocol.

| Tool | Does | Feature function |
| --- | --- | --- |
| `overview` | Note and edge counts, the health checks, last sync, the chunk index; each knowledge feature is its own tool | `graph_health.report` |
| `note_edges` | A note's edges in and out by relation, unresolved links, chunk count | `note_edges` |
| `note_compass` | How a note relates to the notes around it: its relations placed north, south, west, east by what they mean, each note with its label and subtype, plus the plain links, other links, and missing notes | `compass` |
| `neighbourhood` | The notes and edges within 1–2 hops | `neighbourhood` |
| `list_edges` | Edges with their evidence, by note, relation, or kind | `edge_list` |
| `most_wanted`, `orphans`, `reading_gap`, `open_questions`, `hub_notes`, `rule_candidates` | The knowledge features | `knowledge.*` |
| `hierarchy` | Where a note sits in the trees: its paths to each root with ancestors and siblings, the notes below it, its cycles | `hierarchy_focus` |
| `search` | By meaning only: the best passage of each nearest note | `search_chunks` |
| `similar_notes` | The notes nearest a note, linked or not | `similar_notes` |
| `extraction_coverage` | Each block of a Literature note with the Evergreen notes it links or that are close, to decide whether to link, extend a note, or write a new one | `note_blocks` |
| `suggest_links` | Unlinked similar pairs, optionally for one note | `missing_link_pairs` |
| `compare_notes` | Why two notes are close: their best chunk pairs and the notes linked to both | `pair_detail` |
| `explain_path` | The shortest paths between two notes, typed steps first, with evidence | `paths.explain_path` |

## Testing
| Layer | How |
| --- | --- |
| API without Neo4j | `TestClient`: the `Host` check, CORS for the app's origin only, `503` with CORS headers, GET-only routes |
| API with Neo4j | `TestClient` against the throwaway Neo4j: every endpoint's status and shape, `404`, Vietnamese title lookup, both search modes. |
| Schema drift | A unit test compares `create_app().openapi()` with `web/openapi.json` |
| MCP | The server's tools called in-process through the SDK's client, against the same throwaway Neo4j: each tool's result and its default limit |
