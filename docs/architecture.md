# Architecture and code structure

The components, data flow, and repository layout for the project. It builds on `project-plan.md` (phases) and `graph-design.md` (Neo4j schema). Phases 0–3 are built: the parser, sync into Neo4j, and the graph health and knowledge features. Phase 4 is built: chunks, embeddings, search, and missing link suggestions with their evaluation. The backend API and the web app are built (design in `ui-design.md`). Later components appear here so their place is known; their folders are created when their work starts.

The results reach people and other programs through three interfaces over the same code:

| Interface | For | Built |
| --- | --- | --- |
| **CLI** (`vaultgraph`) | Ingestion only: parse the vault, sync it into Neo4j, embed. Results are read in the web app, not the CLI | Yes |
| **Backend API** (`vaultgraph serve`) + **React web app** (`web/`) | Browsing and interacting with the results in a browser; two processes on two ports | Yes |
| **MCP server** (`vaultgraph mcp`) | Chat applications (Claude Desktop, Claude Code, other MCP clients) asking about the vault | Built over Phases 1–4 |

## Principles
1. **The vault is read-only.** The only component allowed to write into the vault is `writeback`, which arrives with the suggestion review queue in Phase 7. Neither the API nor the MCP server writes to the vault.
2. **Parsing is pure.** The parser turns file text into records with no Neo4j access and no file listing, so it can be tested on fixtures alone.
3. **Only `graph` talks to Neo4j.** Every other component goes through it. Cypher lives in `.cypher` files, not in Python strings.
4. **One implementation, three interfaces.** Each feature (most-wanted notes, hubs, hierarchy, …) is one Python function that returns typed records. The CLI, the API, and the MCP server only call these functions and format the result: Markdown, JSON, or an MCP tool result. No feature logic lives in an interface.
5. **Models and LLMs sit behind interfaces.** The embedder and the LLM client are small Python `Protocol`s, so changing the embedding runtime later, or switching between a local and an API LLM, touches one module.
6. **Configuration over code.** The folders, exclusions, relation vocabulary, frontmatter edges, instruction strings, and the API port live in `config.yaml`. Secrets and the vault path live in `.env`.
7. **Every run is idempotent.** Running `sync` twice in a row changes nothing the second time.
8. **Local only.** The API and the web app's server listen on `127.0.0.1`, and so does the MCP server (`make serve-mcp`, Streamable HTTP; a chat application may also start it over stdio). None has authentication, so none is exposed to a network; the API and the MCP server refuse a Host header other than their own, against DNS rebinding.

## Components

| Component | Responsibility | Reads | Writes | Phase |
| --- | --- | --- | --- | --- |
| `config` | Load `config.yaml` and `.env` into typed settings | files | | 0 |
| `vault.scanner` | List every file in the vault with an NFC-normalized path, and mark each as included note, excluded note, or non-note | vault | | 1 |
| `vault.parser` | Turn one note's text into a `ParsedNote`: the node (`EvergreenNote`, `LiteratureNote`, `ReferenceNote` or `ArtifactNote`, each a `NoteBase` with the shared `:Note` properties plus its entity's properties), and beside it the cleaned sections, links, typed relations, and frontmatter edges | file text | | 1 |
| `sync.changes` | Compare scanned files with the `:Note` nodes in Neo4j by `path`, `mtime`, and `body_hash`, and mark each note `new`, `modified`, `unchanged`, or `removed` | scanner, `graph` | | 1 |
| `sync.resolver` | Build the title index from the file list, resolve link targets to note paths, collect `unresolved_targets`, and count dropped links | records, scanner | | 1 |
| `sync.pipeline` | Run scan → detect changes → parse → resolve, and write `output/notes.jsonl` and the sync run report `output/sync-run.md` as debug artifacts | all of the above | `output/` | 1 |
| `sync.runner` | One `sync`: read Neo4j state → pipeline → delete guard → schema → load | `sync.pipeline`, `graph` | Neo4j | 2 |
| `graph` | Neo4j driver, schema setup, loader (`MERGE` by `path`, delete removed notes, rebuild a note's outgoing edges), named query runner | `queries/` (with `queries/schema.cypher`) | Neo4j | 2 |
| `reports` | Feature functions over the graph (graph health in `reports/graph_health.py`; most-wanted notes, orphans, reading gap, open questions, hierarchy, rule candidates in `reports/knowledge.py`) | `graph`, `analytics` | | 2–3 |
| `analytics` | GDS algorithms. Today: PageRank on a temporary in-memory graph, streamed, nothing written. Later: Leiden, betweenness, participation coefficient | `graph` | Neo4j properties (Phase 5) | 3, 5 |
| `api` | HTTP JSON API over the feature functions, on its own port; serves no HTML | feature functions | | UI |
| `web` | React web app on its own port: browse and filter the results, explore the hierarchy and a note's neighbourhood, search; later Q&A and the suggestion review queue | `api` | | UI |
| `mcp` | MCP server: the feature functions as tools for chat applications | feature functions | | UI, grows with 4–7 |
| `embed` | Chunker (one chunk per section, or per block in `chunking.split_by_block` sections), token counter, embedder interface and backends, chunk store, `search_chunks` | records, `graph` | `:Chunk` and `:Block` nodes, `Note.chunked_hash`, `Note.chunked_with` | 4 |
| `suggestions` | Phase 4: `missing_links.py`, read-only: unlinked pairs of similar notes from the stored chunk vectors, similar notes, and recall@k on the typed relations; `blocks.py`, read-only: each block of a Literature note beside the Evergreen notes that hold it, and the evaluation behind `blocks.min_score`. Phase 7: rule, entity, and LLM methods, and the `:Suggestion` store | `graph`, `llm` | Phase 7: `:Suggestion` nodes | 4, 7 |
| `llm` | LLM client interface and prompt templates | config | | 5 |
| `qa` | Local Q&A pipeline: vector hit → graph expansion → rerank → answer with citations | `graph`, `embed`, `llm` | | 6 |
| `writeback` | Write accepted suggestions into notes as `(relation:: [[X]])` | `:Suggestion` | vault | 7 |
| `cli` | Command-line entry point for every component | | | 0 onward |

"UI" is not a phase in `project-plan.md`: the API, web app, and MCP server can start now, with the Phase 3 features, and each later phase adds its endpoints, pages, and tools.

## Data flow

```mermaid
flowchart LR
    V[(Obsidian vault)] --> S[vault.scanner]
    S --> C[sync.changes]
    N[(Neo4j)] --> C
    C -->|new / modified| P[vault.parser]
    P --> R[sync.resolver]
    S --> R
    R --> L[graph.loader]
    L --> N
    R -.debug.-> J[output/notes.jsonl]
    N --> F[feature functions<br/>reports, analytics, later qa, suggestions]
    F --> API[api] --> WEB[React web app]
    F --> MCP[mcp] --> CHAT[chat applications]
    N --> E[embed] --> N
    N --> G[suggestions] --> N
    WEB -.accept, Phase 7.-> W[writeback] -.-> V
```

### One `sync` run
1. **Scan** the vault into a file list.
2. **Detect changes** by reading `path`, `mtime`, and `body_hash` of every `:Note` from Neo4j. A file whose `mtime` is unchanged is skipped without being read. A file whose `mtime` changed is parsed, and its `body_hash` decides whether it really changed.
3. **Build the rebuild set**: new and modified notes, plus notes whose links are affected by the change.
   - For a new note: notes whose `unresolved_targets` contain its `title_key`.
   - For a removed note: notes that had any edge into it, including frontmatter edges.
4. **Parse** the rebuild set.
5. **Resolve** links against the title index built from the file list. The target is the text before any `|`, `#`, or `^`. Frontmatter aliases are not used, matching Obsidian. Links to excluded or non-note files are dropped and counted.
6. **Load** in one transaction for the whole sync: delete removed notes, `MERGE` the parsed notes, then delete and recreate all outgoing note-to-note edges of every note in the rebuild set. A sync that would delete many notes stops first, unless `--allow-deletes` is passed.
7. **Report** counts of new, modified, removed, and rebuilt notes, unresolved targets, dropped links, unknown inline keys, duplicate titles, what was written to Neo4j, and the time of each step, in `output/sync-run.md`.

Link resolution runs in the sync pipeline, so the parser stays pure and `notes.jsonl` already holds resolved targets.

## Feature functions
The shared layer of principle 4. Each function takes a `GraphClient` and plain parameters, and returns typed records (Pydantic models or dataclasses) with full note paths. Formatting is left to the caller: the Markdown reports show file names, the API returns paths, the MCP server returns what a chat model can read.

| Function | Returns | Used by |
| --- | --- | --- |
| graph health (`reports/graph_health.py`: `report()`) | Counts by label, subtype, and edge type; the four checks; duplicate titles; last sync | API, MCP |
| `summary`, `current_summary` (`reports/knowledge.py`) | A count for each knowledge feature; `current_summary` adds the missing links from the process's cache | API, MCP |
| `most_wanted` | Unresolved targets with counts and linking notes | API, MCP |
| `orphans`, `reading_gap`, `open_questions` | Note rows | API, MCP |
| `hub_notes` (over `analytics/hubs.py`) | PageRank rows, or "GDS missing" | API, MCP |
| `hierarchy` | Trees, cycles, notes with several parents; optionally around one note | API, MCP |
| `rules` | Candidate relations with the line to paste | API, MCP |
| `note` (`notes.py`) | One note: properties, edges in and out by type, unresolved targets | API |
| `note_edges` (`notes.py`) | A note's edges in and out by type, unresolved targets, chunk count, without its properties | MCP |
| `resolve_note` (`notes.py`) | The note a path or a title names, in any case, accents optional; the candidates when several match | MCP |
| `neighbourhood` (`notes.py`) | Notes and edges within 1–2 hops of a note, for the graph view | API, MCP |
| `find_notes` (`notes.py`) | Notes by part of their title, for the go-to-note box | API |
| `edge_list` (`edges.py`) | Every note-to-note edge with its evidence; optionally by note, type, or kind | API, MCP |
| `search_chunks`, `search_text` (`embed/search.py`) | The best chunk of each note nearest to a query, by meaning or by words | API (both), MCP (by meaning) |
| `similar_notes`, `pair_detail` (`suggestions/missing_links.py`) | The notes nearest a note; one pair's chunk pairs and the notes linked to both | API, MCP |
| `missing_link_pairs`, `cached_evaluation` (`suggestions/missing_links.py`) | The unlinked similar pairs and their recall, cached in the `Runtime` by graph stamp | API, MCP (pairs) |
| `note_blocks` (`suggestions/blocks.py`) | Each block of a note with its state (linked, short, similar, new), the `blocks.to` notes it links, and its closest others scoring `blocks.min_match_score` or more | API, MCP |
| `evaluate_blocks`, `cached_evaluation` (`suggestions/blocks.py`) | How often the vectors alone rank first the note a block links; score spreads; sets `blocks.min_score` | API |
| `explain_path` (`paths.py`) | The shortest paths between two notes over every edge, typed steps first, each step with its evidence; the distance when longer | API, MCP |

The features have no CLI command or Markdown file: a table in a file was hard to read, so the API and the web app show them (the CLI's Markdown reports were removed on 2026-12-07):

- `reports/graph_health.py` collects graph health.
- `reports/knowledge.py` has one function per feature (`most_wanted()`, `orphans()`, `reading_gap()`, `open_questions()`, `hierarchy()`, `rule_candidates()`; hubs are `analytics.hubs.rank()`), and its `collect()` calls them.

## Backend API
`src/vaultgraph/api/`, started by `vaultgraph serve`. The full UI design, backend and web app, now and per phase, is in `ui-design.md`.

- **Framework:** FastAPI on uvicorn. Responses are Pydantic models, so the OpenAPI schema is generated from the same records the feature functions return, and the web app's TypeScript types are generated from that schema.
- **Read-only** until the Phase 7 review queue. Every endpoint is a `GET` that calls one feature function.
- **One Neo4j driver** for the process, opened at startup and closed at shutdown; the driver is thread-safe.
- **Its own port:** the JSON at `http://127.0.0.1:<api.port>/api/` (default `8765`), Swagger UI at `/docs`. It serves no HTML; the web app runs on its own server (`127.0.0.1:5173`) and calls the API directly.
- **CORS:** only the origins in `api.cors_origins` (the web app's server) may call it from a browser, and only with `GET`. Error responses carry the CORS headers too, so the app can show their messages.
- **Local only:** listens on `127.0.0.1`, and rejects requests whose `Host` header isn't `127.0.0.1` or `localhost` with that port, against DNS rebinding.
- **Fails fast:** a Neo4j that is down doesn't stop the start; `/api/health` reports it, and every other endpoint answers `503` within seconds (short driver timeouts).
- **Errors:** `503` with a message when Neo4j is unavailable, `404` for an unknown note, `422` for bad parameters (FastAPI's default).

The endpoints fall into a few general groups. Exact paths, parameters, and response shapes are left to the API spec.

| Group | Covers | Phase |
| --- | --- | --- |
| Health | System status: whether Neo4j and GDS are reachable, the vault path, the last sync | UI |
| Graph health | Counts by label, subtype, and edge type, the four checks, duplicate titles | UI |
| Knowledge stats | A summary count for each knowledge feature; the rows come from the feature endpoints | UI |
| Knowledge features | One read endpoint per feature function (most-wanted, orphans, reading gap, open questions, hubs, hierarchy, rule candidates), with that function's parameters as query parameters | UI |
| Notes | One note with its edges, and its neighbourhood for the graph view | UI |
| Search | Vector and full-text search over chunks | 4 |
| Paths | The shortest paths between two notes (relationship explanation) | 3 |
| Suggestions | Phase 4: similar notes of one note, every missing link, one pair in full with its chunks, and their recall@k, computed on read and cached until the graph changes; the blocks of one note and their evaluation. Phase 7: the review queue; accepting a suggestion calls `writeback` | 4, 7 |
| Topics | Clusters and the topic map | 5 |
| Ask | Local Q&A with citations | 6 |

The API does not run `sync`. Syncing stays a CLI command, so a browser tab can't start a write.

## Web app
`web/`, a React app in TypeScript, built with Vite, on its own port (`npm run dev`, or `npm run preview` for the built app). It finds the API through `VITE_API_URL` in `web/.env`.

- **Data:** TanStack Query, over a small client generated from the API's OpenAPI schema (`openapi-typescript`), so a renamed field is a type error in the web app.
- **Pages:** the top bar is the feature map: after Home, one section per group of `feature-map.md` in its order, and one tab per feature, named as there (`ui-design.md`, Navigation).

| Section | Tabs now | Later |
| --- | --- | --- |
| Home | One page: health strip, a card per section, the Recall search box | "This week" card (5+) |
| Connect | Suggested links, Logical inference | Typed relations, Cross-domain analogies, Contradictions (7) |
| Understand | Hub notes, Hierarchy, Relationship explanation | Topics with the topic map, Bridge notes (5) |
| Evaluate | Reading gap, Most-wanted, Orphans, Open questions | Topic depth (5), Self-quiz (7) |
| Recall | Search, by meaning or by words | Local Q&A (6), Global Q&A, Position summary, Timeline |
| Act | Appears with its first feature | Review queue (7), Weekly report (5+), Next actions, Bridge note drafts |

  Outside the top bar: the Note page (properties, typed edges in and out, unresolved links, hierarchy, a graph of its neighbourhood), reached from every note name, and Graph health, reached from the status dot.

- **Graph view:** Cytoscape.js for the neighbourhood and hierarchy graphs.
- **Notes are shown by file name**; the full path is in the note page.
- **Build:** `npm run build` writes `web/dist/`, which `npm run preview` serves on the app's port. Node 24 is the required runtime.

## MCP server
`src/vaultgraph/mcp/server.py`, with the official Python MCP SDK (`mcp`). `make serve-mcp` (`vaultgraph mcp --http`) serves it at `http://127.0.0.1:<mcp.port>/mcp` for every chat session, so the embedding model and the cache are shared; `vaultgraph mcp` alone talks over stdio to a chat application that starts it. `README.md` has the setup.

- **Beside an Obsidian MCP server, not in place of one.** Reading a note, its frontmatter, listing notes, and search by words are the Obsidian server's job; this server has no tool for them. Its results give each note's vault path, which the agent passes to the Obsidian server.
- **Each tool** resolves its note arguments (`resolve_note`: a path or a title, accents optional), calls one feature function, and cuts the result to fit a chat context. List tools take `limit` (`mcp.default_limit`, at most `mcp.max_limit`) and `offset`, and return `items`, `total`, `offset`, and `has_more`. Chunk texts are cut to `mcp.excerpt_chars`.
- **Read-only, always.** The server's Neo4j client runs every query in a read transaction, so a write fails instead of happening (GDS's in-memory projection for hubs is allowed there). Accepting suggestions and writing to the vault happen only in the web app's review queue, where a person decides.
- **A `Runtime`** (`runtime.py`), as in the API: settings, one read-only driver with short timeouts, the embedding model loaded on the first search, and the all-pairs pass cached by graph stamp, so a `sync` or `embed` shows on the next call. Nothing is computed at start-up, and a Neo4j that is down doesn't stop the start.
- **Errors** are tool errors that say what to do: start Neo4j, run `vaultgraph embed`, start the server with `--extra embed`, or which notes a title could mean. Logs go to stderr; stdout carries the protocol.

| Tool | Does | Feature function |
| --- | --- | --- |
| `overview` | Note and edge counts, the health checks, last sync, the knowledge summary, the chunk index | `graph_health.report`, `knowledge.current_summary` |
| `note_edges` | A note's edges in and out by relation, unresolved links, chunk count | `note_edges` |
| `neighbourhood` | The notes and edges within 1–2 hops | `neighbourhood` |
| `list_edges` | Edges with their evidence, by note, relation, or kind | `edge_list` |
| `most_wanted`, `orphans`, `reading_gap`, `open_questions`, `hub_notes`, `hierarchy`, `rule_candidates` | The knowledge features | `knowledge.*` |
| `search` | By meaning only: the best passage of each nearest note | `search_chunks` |
| `similar_notes` | The notes nearest a note, linked or not | `similar_notes` |
| `extraction_coverage` | Each block of a Literature note with the Evergreen notes it links or that are close, to decide whether to link, extend a note, or write a new one | `note_blocks` |
| `suggest_links` | Unlinked similar pairs, optionally for one note | `missing_link_pairs` |
| `compare_notes` | Why two notes are close: their best chunk pairs and the notes linked to both | `pair_detail` |
| `explain_path` | The shortest paths between two notes, typed steps first, with evidence | `paths.explain_path` |
| `cluster_report` | Topics and bridge notes | Phase 5 |
| `ask` | Local Q&A with citations | Phase 6 |

## Code structure
The Python package and the CLI command are both named `vaultgraph`.

```
obsidian_knowledge_base/
├── docs/                       # design documents
├── pyproject.toml              # P0: uv project, `vaultgraph` CLI entry point
├── docker-compose.yml          # P0: Neo4j 5 + APOC + GDS
├── config.yaml                 # P0: folders, exclusions, vocabulary, frontmatter edges; UI: api.port, api.cors_origins
├── .env.example                # P0: Neo4j credentials, vault path
├── Makefile                    # P0: shortcuts for the main workflows
├── queries/                    # named Cypher, one per file
│   ├── schema.cypher           # P2: constraints and indexes; P4: chunk constraint and full-text index (applied whole)
│   ├── sync/                   # P1: note_state, the sync state read by change detection
│   ├── load/                   # P2: loader queries
│   ├── graph_health/           # P2: graph health
│   ├── knowledge/              # P3: one query per knowledge feature (reports/knowledge.py)
│   │   ├── most_wanted.cypher
│   │   ├── orphans.cypher
│   │   ├── reading_gap.cypher
│   │   ├── open_questions.cypher
│   │   └── hierarchy.cypher    # hierarchy edges; trees and cycles built in Python
│   ├── hubs/                   # P3: GDS check, project, PageRank stream, drop
│   ├── rules/                  # P3: inference rules, return candidates only
│   ├── embed/                  # P4: chunk state and writes, vector index, search
│   ├── blocks/                 # P4: one note's blocks, their nearest and linked notes (suggestions/blocks.py)
│   ├── notes/                  # UI: one note, its neighbourhood, find by title
│   └── paths/                  # P3: shortest paths between two notes, their steps and notes
├── src/vaultgraph/
│   ├── config.py               # P0: typed settings from config.yaml + .env
│   ├── cli.py                  # P0: `vaultgraph` commands
│   ├── flow.py                 # P4: `vaultgraph pipeline`: sync, then embed
│   ├── models/                 # records, one module per graph
│   │   ├── domain.py           # P1: note nodes (NoteBase + one class per entity), ParsedNote, Link, TypedRelation, FrontmatterLink, sync records
│   │   ├── lexical.py          # P1: Section; P4: Chunk (with its block fields)
│   │   └── subject.py          # Entity, mentions, resolution (not scheduled yet)
│   ├── text.py                 # P1: NFC + case-fold keys, link target parsing
│   ├── vault/                  # P1: read the vault (no Neo4j)
│   │   ├── scanner.py          # list every file, mark included / excluded
│   │   └── parser/             # one note's text → ParsedNote
│   │       ├── frontmatter.py  # YAML, aliases, tags, frontmatter edge fields
│   │       ├── cleaner.py      # strip rules
│   │       ├── sections.py     # kept sections, heading_path, order
│   │       ├── links.py        # wikilinks and embeds
│   │       ├── fields.py       # typed relations
│   │       ├── entities.py     # per-entity properties (Evergreen, Literature, Reference, Artifact)
│   │       └── note.py         # assemble record, hashes
│   ├── sync/                   # P1–2: keep Neo4j in step with the vault
│   │   ├── changes.py          # new / modified / removed vs Neo4j
│   │   ├── resolver.py         # link target → note path
│   │   ├── pipeline.py         # scan → changes → parse → resolve
│   │   └── runner.py           # P2: state → pipeline → delete guard → schema → load
│   ├── graph/                  # P2: the only code that talks to Neo4j
│   │   ├── client.py           # driver, sessions, run queries/*.cypher by name; read-only mode for the API and MCP
│   │   ├── schema.py           # apply schema.cypher
│   │   ├── rows.py             # parsed notes → node and edge rows (no Neo4j)
│   │   └── loader.py           # MERGE notes, rebuild edges, delete removed
│   ├── reports/                # P2–3: feature functions over the graph
│   │   ├── graph_health.py     # counts, checks, duplicate titles
│   │   └── knowledge.py        # most-wanted, orphans, reading gap, open questions, hierarchy, rules
│   ├── analytics/              # P3: PageRank; P5: Leiden, bridges
│   │   └── hubs.py
│   ├── notes.py                # UI: note(), neighbourhood(), find_notes(), resolve_note(), note_edges()
│   ├── edges.py                # UI: edge_list()
│   ├── runtime.py              # UI: what the API and the MCP server hold: settings, read-only client, embedder, cache
│   ├── paths.py                # P3: explain_path(), the relationship explanation
│   ├── api/                    # UI: FastAPI app
│   │   ├── app.py              # app factory, lifespan (driver), Host check, CORS, error handlers
│   │   ├── deps.py             # the routes reach the Runtime through the request
│   │   ├── server.py           # the app uvicorn runs for `vaultgraph serve`
│   │   ├── openapi.py          # print the OpenAPI schema for web/
│   │   ├── models.py           # response models (shared with the OpenAPI schema)
│   │   └── routes/             # one module per area: health, graph health, knowledge, notes, edges, search, suggestions, blocks, paths; later topics, ask
│   ├── mcp/                    # UI: MCP server
│   │   └── server.py           # tools over the feature functions, paging, HTTP or stdio
│   ├── embed/                  # P4: chunking + embeddings
│   │   ├── chunker.py          # ParsedNote → chunks (pure); blocks, link_keys, the chunking stamp
│   │   ├── tokens.py           # token counter over chunking.tokenizer
│   │   ├── embedder.py         # Backend protocol, Embedder (instruction, batching, checks, normalization)
│   │   ├── backends/           # make_embedder(); local.py (sentence-transformers)
│   │   ├── store.py            # chunk state, reuse, writes, sweep, model check, rebuild
│   │   ├── runner.py           # one `embed` run, output/embed-run.md
│   │   └── search.py           # search_chunks() feature function
│   ├── suggestions/            # P4, P7: candidate edges for review
│   │   ├── missing_links.py    # P4: similar notes, missing links, their evaluation
│   │   └── blocks.py           # P4: note_blocks(), evaluate_blocks()
│   ├── llm/                    # P5: LLM client, prompts
│   ├── qa/                     # P6: local Q&A with citations
│   └── writeback/              # P7: accepted suggestions → vault
├── web/                        # UI: React app (TypeScript, Vite)
│   ├── package.json            # dev, build, preview, test, typecheck, gen:api
│   ├── vite.config.ts          # dev and preview servers on 127.0.0.1:5173
│   ├── .env                    # VITE_API_URL: where the app finds the API
│   ├── openapi.json            # generated from the API, committed
│   ├── src/
│   │   ├── api/                # generated OpenAPI types (schema.ts), typed client, one hook per endpoint
│   │   ├── sections.ts         # the sections (the feature map's groups) and their tabs
│   │   ├── pages/              # one folder per section (home, connect, understand, evaluate, recall), plus note, health
│   │   └── components/         # layout, tables, trees, graph view, note links
│   └── dist/                   # gitignored: build output served by `npm run preview`
├── tests/
│   ├── fixtures/vault/         # P1: real sample notes
│   ├── expected/               # P1: expected ParsedNotes
│   ├── unit/                   # parser, resolver, rows, report rendering (no Neo4j)
│   └── integration/            # sync, features, API, MCP on a throwaway Neo4j
└── output/                     # gitignored: notes.jsonl, sync-run.md, embed-run.md, pipeline-run.md
```

## CLI commands

| Command | Does | Phase |
| --- | --- | --- |
| `vaultgraph config` | Print the effective settings, secrets masked | 0 |
| `vaultgraph parse <file>` | Print the `ParsedNote` for one note, for debugging the parser | 1 |
| `vaultgraph schema` | Apply constraints and indexes | 2 |
| `vaultgraph sync` | Run the sync pipeline and load Neo4j. `--full` ignores `mtime` and rebuilds every note; `--dry-run` writes only `output/`; `--offline` doesn't read Neo4j; `--allow-deletes` skips the delete guard. | 1–2 |
| `vaultgraph serve` | Run the backend API on `127.0.0.1:<api.port>`; `--port`, `--reload`. The web app runs on its own port | UI |
| `vaultgraph mcp` | Run the MCP server: `--http` on 127.0.0.1 (`make serve-mcp`), or over stdio for a chat application to start | UI |
| `vaultgraph embed` | Chunk and embed new or changed notes, write `output/embed-run.md`. `--full` re-chunks every note; `--rebuild` drops the index and all chunks first; `--dry-run` writes nothing. | 4 |
| `vaultgraph pipeline` | The full flow: `sync`, then `embed`, in one run; notes sync parsed go to embed as they are. Writes `output/pipeline-run.md`. `--full`, `--allow-deletes` as for `sync`. | 4 |
| `vaultgraph suggest` | Store suggestions for the review queue, if it needs them stored | 7 |
| `vaultgraph cluster` | Run Leiden, name topics, write the topic map | 5 |
| `vaultgraph ask "<question>"` | Local Q&A | 6 |

Makefile: `make sync`, `make embed`, and `make pipeline` run ingestion, `make serve-api` runs the API, `make serve-mcp` the MCP server, and `make serve-web` runs the web app's dev server (installing its packages first when needed). The web app's other commands (`npm run build`, `npm run preview`, `npm test`, `npm run gen:api`) run in `web/`, so they get no Makefile target.

## Libraries

| Need | Library |
| --- | --- |
| Project and environment | `uv` |
| CLI | `typer` |
| Settings and records | `pydantic`, `pydantic-settings` |
| Frontmatter | `python-frontmatter` |
| Markdown structure (headings, code fences) | `markdown-it-py`, with regex for wikilinks and inline fields |
| Neo4j | `neo4j` (official driver); GDS through Cypher procedures |
| Embeddings | `sentence-transformers` (Qwen3-Embedding-0.6B, local), `tokenizers` for chunk sizes |
| Backend API | `fastapi`, `uvicorn` |
| MCP server | `mcp` (official Python SDK) |
| Web app | React, TypeScript, Vite, TanStack Query, `openapi-typescript`, Cytoscape.js |
| Tests | `pytest`, `testcontainers` (throwaway Neo4j with GDS); Vitest and React Testing Library for the web app |

## Testing
- **Unit tests** run the parser and resolver on `tests/fixtures/vault/` and compare with `tests/expected/`, and test row building and report rendering on hand-built records. They need no Neo4j and run in seconds.
- **Integration tests** (`make test-integration`) start a throwaway Neo4j with GDS, run `sync` on the fixture vault or a small vault built per test, and check node and edge counts and the feature queries. A second `sync` must report zero changes. Settings come only from the container, never from `.env`.
- **API tests** use FastAPI's `TestClient` on the same throwaway Neo4j: each endpoint's status and JSON shape, the `Host` check, `503` when Neo4j is down.
- **MCP tests** call the server's tools in-process through the SDK's client, against the same throwaway Neo4j, and check each tool's result and its default limit.
- **Web app tests** render pages with Vitest and React Testing Library against mocked API responses typed from the OpenAPI schema; `tsc --noEmit` catches API drift.
- **Real-vault check:** after each parser change, run `vaultgraph sync --full` on the real vault and read the Graph health page. Large shifts in counts point to a parsing bug.
