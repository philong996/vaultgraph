# Architecture and code structure

The whole system: principles, components and how they interact, the feature functions every interface shares, and the repository layout. It builds on `project-plan.md` (the plan) and `graph-design.md` (Neo4j schema). This document describes only what is built; planned work is in `project-plan.md` and `feature-map.md`.

The results reach people and other programs through interfaces over the same code. Each has its own document:

| Interface | For | Runs on | Document |
| --- | --- | --- | --- |
| **CLI** (`vaultgraph`) | Ingestion only: parse the vault, sync it into Neo4j, embed. Results are read in the web app or the MCP server, not the CLI | the terminal | `cli.md` |
| **Backend API** (`vaultgraph serve`) | The JSON the web app reads | `127.0.0.1:8765` (`api.port`) | `backend.md` |
| **Web app** (`web/`) | Browsing and interacting with the results in a browser | `127.0.0.1:5173` | `frontend.md` (code), `ui-design.md` (pages) |
| **MCP server** (`vaultgraph mcp`) | Chat applications (Claude Desktop, Claude Code, other MCP clients) asking about the vault | `127.0.0.1:8766` (`mcp.port`), or stdio | `mcp.md` |

The API and the web app are two processes on two ports; each starts, restarts, and is developed on its own. The app talks only to the API, the API and the MCP server only to feature functions, and feature functions to Neo4j only through `graph`.

## Principles
1. **The vault is read-only.** No component writes to it.
2. **Parsing is pure.** The parser turns file text into records with no Neo4j access and no file listing, so it can be tested on fixtures alone.
3. **Only `graph` talks to Neo4j.** Every other component goes through it. Cypher lives in `.cypher` files, not in Python strings.
4. **One implementation, three interfaces.** Each feature (most-wanted notes, hubs, hierarchy, …) is one Python function that returns typed records. The CLI, the API, and the MCP server only call these functions and format the result: Markdown, JSON, or an MCP tool result. No feature logic lives in an interface.
5. **Models sit behind interfaces.** The embedding backend is a small Python `Protocol`, so changing the embedding runtime touches one module.
6. **Configuration over code.** The folders, exclusions, relation vocabulary, frontmatter edges, instruction strings, and the API port live in `config.yaml`. Secrets and the vault path live in `.env`.
7. **Every run is idempotent.** Running `sync` twice in a row changes nothing the second time.
8. **Local only.** The API and the web app's server listen on `127.0.0.1`, and so does the MCP server (`make serve-mcp`, Streamable HTTP; a chat application may also start it over stdio). None has authentication, so none is exposed to a network; the API and the MCP server refuse a Host header other than their own, against DNS rebinding.

## Components

| Component | Responsibility | Reads | Writes |
| --- | --- | --- | --- |
| `config` | Load `config.yaml` and `.env` into typed settings | files | |
| `ingestion.scanner` | List every file in the vault with an NFC-normalized path, and mark each as included note, excluded note, or non-note | vault | |
| `ingestion.parser` | Turn one note's text into a `ParsedNote`: the node (`EvergreenNote`, `LiteratureNote`, `ReferenceNote` or `ArtifactNote`, each a `NoteBase` with the shared `:Note` properties plus its entity's properties), and beside it the cleaned sections, links, typed relations, and frontmatter edges | file text | |
| `ingestion.changes` | Compare scanned files with the `:Note` nodes in Neo4j by `path`, `mtime`, and `body_hash`, and mark each note `new`, `modified`, `unchanged`, or `removed` | scanner, `graph` | |
| `ingestion.resolver` | Build the title index from the file list, resolve link targets to note paths, collect `unresolved_targets`, and count dropped links | records, scanner | |
| `ingestion.parse` | Run scan → detect changes → parse → resolve, and write `output/notes.jsonl` and the sync run report `output/sync-run.md` as debug artifacts | all of the above | `output/` |
| `ingestion.rows`, `.schema`, `.loader` | Parsed notes → node and edge rows (pure); apply `queries/schema.cypher`; `MERGE` notes by `path`, delete removed notes, rebuild a note's outgoing edges | records, `graph` | Neo4j |
| `ingestion.sync` | One `sync`: read Neo4j state → parse → delete guard → schema → load | `ingestion.parse`, `graph` | Neo4j |
| `ingestion.chunker`, `.tokens` | Notes → chunks, one per section, or per block in `chunking.split_by_block` sections (pure); the token counter | records | |
| `ingestion.chunks`, `.embed` | One `embed`: the notes to chunk again, vector reuse, batched chunk writes, the vector index, sweep, rebuild; `output/embed-run.md` | chunker, `embedding`, `graph` | `:Chunk` and `:Block` nodes, `Note.chunked_hash`, `Note.chunked_with` |
| `ingestion.flow` | `vaultgraph pipeline`: sync, then embed, in one process | `ingestion.sync`, `ingestion.embed` | Neo4j |
| `graph` | Shared by both paths: the Neo4j driver and named query runner (`client`, with a read-only mode for the servers), and the reads of the stored chunks and vector index (`store`: dimensions, chunk count, model check) | `queries/` | |
| `embedding` | Shared by both paths: the embedder interface and backends; `embed` writes vectors with it, the servers embed a search query | model files | |
| `features` | The read path: every feature function, one module per feature (Feature functions below). Read-only; hub notes and topic clusters run PageRank and Leiden on a temporary in-memory GDS graph, and missing links and the reading gap's blocks read the stored chunk vectors | `graph` | |
| `api` | HTTP JSON API over the feature functions, on its own port; serves no HTML (`backend.md`) | feature functions | |
| `web` | React web app on its own port: browse and filter the results, explore the hierarchy and a note's neighbourhood, search, suggested links (`frontend.md`, `ui-design.md`) | `api` | |
| `mcp` | MCP server: the feature functions as tools for chat applications (`mcp.md`) | feature functions | |
| `cli` | Command-line entry point for every component (`cli.md`) | | |

## How the components interact

```mermaid
flowchart LR
    V[(vault)] -->|read| ING
    CLI[cli] --> ING["ingestion:<br/>sync, embed, pipeline"]
    ING -->|write| G[graph]

    WEB[web app] --> API[api]
    CHAT[chat application] --> MCP[mcp]
    API --> FF["feature functions<br/>(through the Runtime)"]
    MCP --> FF
    FF -->|read| G

    G --> N[(Neo4j)]
```

Two paths meet only at `graph`: the CLI writes, the servers read. Left out to keep the picture simple: `config`, which every component reads; `embedding`, the model, which `embed` uses to write vectors and the servers use to embed a search; and the CLI starting the two servers.

- **Two paths, one gate to Neo4j.** The write path is `ingestion/` and runs only from the CLI: `sync` scans and parses the vault and loads the domain graph; `embed` chunks the same notes, sends new text to the embedding model, and writes the chunks; `pipeline` (`ingestion.flow`) runs both. The read path is `features/` and runs in the two servers; it never imports `ingestion`. Both go through `graph`, the only code that talks to Neo4j, and through the `.cypher` files in `queries/`.
- **The servers hold a `Runtime`** (`backend.md`): the settings, a read-only `GraphClient`, the embedder (loaded on the first search, dropped after a quiet spell), and the caches by graph stamp. A route or a tool resolves its arguments, calls one feature function with what the `Runtime` holds, and returns the result. The feature functions don't know which interface called them.
- **Feature functions call each other only downward:** `compass` builds on `note`; `linked_notes` on `note`, `topic_clusters`, and `topic_map`; `note_topic` on `linked_notes`, `topic_map`, and `bridge_notes`; `reading_gap` reuses `missing_links`' scoring; `relationship` builds on `edges`; `missing_links` and `search` read the stored vectors' index through `graph.store`. What several features return (`NoteRef`, `EdgeNote`), the filter by note type and subtype (`kind`), and the GDS check are in `features/common.py`.
- **`embed` reuses the sync's reading code:** the same scanner and parser, so a note is chunked from exactly what `sync` loaded. In `pipeline`, the notes `sync` parsed are handed to `embed` as they are.
- **The CLI only starts the servers** (`serve`, `mcp`); it never calls a feature function. The web app reaches the data only through the API, and a chat application only through the MCP server.

One read request, from a page to Neo4j and back:

```mermaid
sequenceDiagram
    participant W as web app
    participant A as api route
    participant R as Runtime
    participant F as feature function
    participant G as graph
    participant N as Neo4j
    W->>A: GET /api/... (TanStack Query)
    A->>R: client, embedder, cache
    A->>F: call with parameters
    F->>G: run queries/<area>/<name>.cypher
    G->>N: read transaction
    N-->>G: rows
    G-->>F: rows
    F-->>A: typed records (Pydantic)
    A-->>W: JSON response model
```

An MCP tool call takes the same path, with the tool in place of the route. The steps of one `sync`, `embed`, and `pipeline` run, and the reports each writes, are in `cli.md`.

## Feature functions
The shared layer of principle 4. Each function takes a `GraphClient` and plain parameters, and returns typed records (Pydantic models or dataclasses) with full note paths. Formatting is left to the caller: the Markdown reports show file names, the API returns paths, the MCP server returns what a chat model can read.

They live in `src/vaultgraph/features/`, one module per feature, named after the feature's tab in `web/src/sections.ts` (or its page, for the pages outside the sections). The name is the same in every layer:

| Layer | Where |
| --- | --- |
| Feature function and its records | `features/<name>.py` |
| Its Cypher | `queries/<name>/*.cypher` |
| Its API route | `api/routes/<name>.py` |
| Its MCP tool | `mcp/server.py`, calling `<name>_feature` |
| Its unit tests | `tests/unit/test_<name>.py` |

| Module | Functions | Returns | Used by |
| --- | --- | --- | --- |
| `graph_health` | `report()` | Counts by label, subtype, and edge type; the four checks; duplicate titles; last sync | API, MCP |
| `most_wanted` | `most_wanted` | Unresolved targets with counts and linking notes | API |
| `orphans` | `orphans` | Note rows, of one type and subtype when asked | API, MCP |
| `open_questions` | `open_questions` | Note rows | API |
| `reading_gap` | `reading_gap` | Literature notes with no Evergreen link, and those with blocks to review | API |
| `reading_gap` | `note_blocks` | Each block of a note with its state (linked, short, similar, new), the `blocks.to` notes it links, and its closest others scoring `blocks.min_match_score` or more | API, MCP |
| `reading_gap` | `evaluate_blocks`, `cached_evaluation` | How often the vectors alone rank first the note a block links; score spreads; sets `blocks.min_score` | API |
| `hubs` | `hub_notes` | PageRank rows (ranked over the whole vault, then kept to one type and subtype when asked), or "GDS missing" | API, MCP |
| `topic_clusters` | `topic_clusters`, `cached_topic_clusters` | The topics Leiden finds in the links, each with its notes and subtopics (one layer per entry of `topics.layers`); how many notes are in a topic, in a small group, or without links; or "GDS missing". Cached in the `Runtime` by graph stamp | API, MCP (through the features below) |
| `topic_map` | `topic_map`, `cached_topic_map` | The topics and the edges between them, each weighted by its linked note pairs, with its relationships by kind; or "GDS missing". From the cached topics, so it agrees with them | API |
| `topic_map` | `topic_edge_detail`, `explain_topic_edge` | What joins two topics: the note pairs (typed relations first), the notes in most of them, and the subtopics | API |
| `topic_map` | `topic_table` | The topics as rows of counts, with how many other topics each links to, and how many notes are in a topic, in a small group, or without links | MCP |
| `note_topic` | `note_topic` | One note's topic and subtopic, its links inside and outside, and its row of the bridge notes: the note page's Topic panel, put together from `linked_notes`, `topic_table`, and `cached_bridge_notes` | MCP |
| `bridge_notes` | `filter_bridge_notes` | The bridge notes of one type, subtype, kind, or topic, with the rank each has among all | MCP |
| `bridge_notes` | `bridge_notes`, `cached_bridge_notes` | The notes of any type linked to another topic, ranked by betweenness, each with its spread (participation coefficient), the topics and notes it connects to, and its kind (Key connector, Main exit, Possible connection, Local note: which of the two is at or above `bridge_notes.high_percentile` of all bridge notes' values); or "GDS missing". From the cached topics and the same links. Cached in the `Runtime` by graph stamp | API, MCP |
| `hierarchy` | `hierarchy_index` | One row per tree (root, size, depth, last change), and the cycles | API |
| `hierarchy` | `hierarchy_focus` | One note's paths to each root, with ancestors and siblings, and the notes below it | API, MCP |
| `hierarchy` | `hierarchy_search` | Notes by title, those in a tree first, each with its place | API |
| `inference` | `rules` | Candidate relations with the line to paste | API |
| `relationship` | `explain_path` | The shortest paths between two notes over every edge, typed steps first, each step with its evidence; the distance when longer | API, MCP |
| `missing_links` | `similar_notes`, `pair_detail` | The notes nearest a note; one pair's chunk pairs and the notes linked to both | API |
| `missing_links` | `missing_link_pairs`, `cached_evaluation` | The unlinked similar pairs and their recall, cached in the `Runtime` by graph stamp | API |
| `search` | `search_chunks`, `search_text` | The best chunk of each note nearest to a query, by meaning or by words, among one type and subtype when asked | API (both), MCP (by meaning) |
| `note` | `note` | One note: properties, edges in and out by type, unresolved targets | API |
| `note` | `note_list` | Every note with its type, size, and links, for the notes list | API |
| `compass` | `compass` | A note's relations placed around it by `relations.compass`, with the plain links, other links, and unresolved targets | API, MCP |
| `linked_notes` | `linked_notes` | Each note linked with a note, once: its relations, the headings the links are under, and its topic and subtopic; with the links inside the topic, the bridges to other topics, and the nearby topics no link reaches | API |
| `neighbourhood` | `neighbourhood` | Notes and edges within 1–2 hops of a note, for the graph view | API |
| `find` | `find_notes` | Notes by part of their title, for the go-to-note box | API |
| `find` | `resolve_note` | The note a path or a title names, in any case, accents optional; the candidates when several match | MCP |
| `edges` | `edge_list` | Every note-to-note edge with its evidence; optionally by note, type, or kind | API |


## Code structure
The Python package and the CLI command are both named `vaultgraph`.

```
obsidian_knowledge_base/
├── docs/                       # design documents
├── pyproject.toml              # uv project, `vaultgraph` CLI entry point
├── docker-compose.yml          # Neo4j 5 + APOC + GDS
├── config.yaml                 # folders, exclusions, vocabulary, frontmatter edges, api.port, api.cors_origins
├── .env.example                # Neo4j credentials, vault path
├── Makefile                    # shortcuts for the main workflows
├── queries/                    # named Cypher, one per file
│   ├── schema.cypher           # constraints and indexes, chunk constraint and full-text index (applied whole)
│   ├── sync/                   # note_state, the sync state read by change detection
│   ├── load/                   # loader queries
│   ├── gds/                    # shared by the features that run GDS: its version, dropping a temporary graph
│   ├── embed/                  # chunk state, writes, and reads (graph.store); vector index
│   └── <feature>/              # one folder per module of features/: graph_health/, most_wanted/,
│                               # topic_clusters/, topic_map/, bridge_notes/, hierarchy/, hubs/, relationship/, missing_links/, note/, …
├── src/vaultgraph/
│   ├── config.py               # typed settings from config.yaml + .env
│   ├── cli.py                  # `vaultgraph` commands
│   ├── models/                 # records, one module per graph
│   │   ├── domain.py           # note nodes (NoteBase + one class per entity), ParsedNote, Link, TypedRelation, FrontmatterLink, sync records, LINKS_TO
│   │   ├── lexical.py          # Section, Chunk (with its block fields)
│   ├── text.py                 # NFC + case-fold keys, link target parsing
│   ├── graph/                  # shared: the only code that holds the Neo4j driver
│   │   ├── client.py           # driver, sessions, run queries/*.cypher by name; read-only mode for the API and MCP
│   │   └── store.py            # stored chunks and vector index: dimensions, chunk count, model check
│   ├── embedding/              # shared: the embedding model
│   │   ├── embedder.py         # Backend protocol, Embedder (instruction, batching, checks, normalization)
│   │   └── backends/           # make_embedder(); local.py (sentence-transformers)
│   ├── ingestion/              # the write path, run only by the CLI
│   │   ├── scanner.py          # list every file, mark included / excluded
│   │   ├── parser/             # one note's text → ParsedNote (no Neo4j)
│   │   │   ├── frontmatter.py  # YAML, aliases, tags, frontmatter edge fields
│   │   │   ├── cleaner.py      # strip rules
│   │   │   ├── sections.py     # kept sections, heading_path, order
│   │   │   ├── links.py        # wikilinks and embeds
│   │   │   ├── fields.py       # typed relations
│   │   │   ├── entities.py     # per-entity properties (Evergreen, Literature, Reference, Artifact)
│   │   │   └── note.py         # assemble record, hashes
│   │   ├── changes.py          # new / modified / removed vs Neo4j
│   │   ├── resolver.py         # link target → note path
│   │   ├── parse.py            # scan → changes → parse → resolve, notes.jsonl, sync-run.md
│   │   ├── rows.py             # parsed notes → node and edge rows (no Neo4j)
│   │   ├── schema.py           # apply schema.cypher
│   │   ├── loader.py           # MERGE notes, rebuild edges, delete removed
│   │   ├── sync.py             # one `sync`: state → parse → delete guard → schema → load
│   │   ├── chunker.py          # ParsedNote → chunks (pure); blocks, link_keys, the chunking stamp
│   │   ├── tokens.py           # token counter over chunking.tokenizer
│   │   ├── chunks.py           # chunk state, reuse, writes, vector index, sweep, rebuild
│   │   ├── embed.py            # one `embed` run, output/embed-run.md
│   │   └── flow.py             # `vaultgraph pipeline`: sync, then embed
│   ├── runtime.py              # what the API and the MCP server hold: settings, read-only client, embedder, cache
│   ├── features/               # the read path: one module per feature (Feature functions above)
│   │   ├── common.py           # NoteRef, EdgeNote: what several features return; the GDS check and drop
│   │   ├── graph_health.py     # counts, checks, duplicate titles
│   │   ├── most_wanted.py, orphans.py, open_questions.py, reading_gap.py
│   │   ├── topic_clusters.py, topic_map.py, bridge_notes.py, hubs.py, hierarchy.py, relationship.py
│   │   ├── inference.py, missing_links.py
│   │   ├── search.py
│   │   └── note.py, compass.py, linked_notes.py, note_topic.py, neighbourhood.py, find.py, edges.py
│   ├── api/                    # FastAPI app, one route module per feature (backend.md)
│   └── mcp/                    # MCP server (mcp.md)
├── web/                        # React app, TypeScript and Vite (layout in frontend.md)
├── scripts/                    # thin wrappers around the CLI (cli.md)
├── tests/
│   ├── fixtures/vault/         # real sample notes
│   ├── expected/               # expected ParsedNotes
│   ├── unit/                   # parser, resolver, rows, chunker; test_<feature>.py for each feature's pure parts (no Neo4j)
│   └── integration/            # sync, features, API, MCP on a throwaway Neo4j
└── output/                     # gitignored: notes.jsonl, sync-run.md, embed-run.md, pipeline-run.md
```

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
| Web app | React, TypeScript, Vite, TanStack Query, `openapi-typescript`, Cytoscape.js, D3 (`d3-force`, `d3-hierarchy`, `d3-shape`) |
| Tests | `pytest`, `testcontainers` (throwaway Neo4j with GDS); Vitest and React Testing Library for the web app |

## Adding a feature, end to end
Pick the feature's name first: its tab's id in `sections.ts`, in snake_case. Every file below uses it.

1. **Query:** `.cypher` files in `queries/<name>/`.
2. **Feature function:** `features/<name>.py`, returning a Pydantic model. Unit-test the pure parts on hand-built rows in `tests/unit/test_<name>.py`.
3. **Route:** a `GET` in `api/routes/<name>.py`, added to the routers in `api/app.py`, that calls the function; parameters with bounds (`limit: int = Query(20, ge=1, le=200)`). Integration-test status and shape with `TestClient` on the throwaway Neo4j (`backend.md`).
4. **MCP tool**, only when a chat model needs it to answer a question no other tool answers (a list the person works through stays in the web app): a tool in `mcp/server.py` over the same function, the module imported as `<name>_feature` (`mcp.md`).
5. **Types:** `npm run gen:api` in `web/`; commit `openapi.json` and `schema.ts`.
6. **Hook:** one function in `web/src/api/hooks.ts`.
7. **UI:** a tab page under `pages/<section>/` or a panel on the note page, built from the shared components (`frontend.md`); a Vitest test against a mocked response.
8. **Navigation:** a tab in the section of its feature-map group, at its place in the group's order (`sections.ts` and `App.tsx`), named as the feature map names it, with a one-sentence `description` of what it is for, which Home and the tab's tooltip show (`ui-design.md`, Navigation).
9. **Docs:** the endpoint in `backend.md`, the tool in `mcp.md`, the page in `ui-design.md`, and the function in Feature functions above.

## Testing
- **Unit tests** run the parser and resolver on `tests/fixtures/vault/` and compare with `tests/expected/`, and test row building and report rendering on hand-built records. They need no Neo4j and run in seconds.
- **Integration tests** (`make test-integration`) start a throwaway Neo4j with GDS, run `sync` on the fixture vault or a small vault built per test, and check node and edge counts and the feature queries. A second `sync` must report zero changes. Settings come only from the container, never from `.env`.
- **API and MCP tests** run on the same throwaway Neo4j (`backend.md` and `mcp.md`, Testing).
- **Web app tests** use Vitest against mocked API responses (`frontend.md`, Testing).
- **Real-vault check:** after each parser change, run `vaultgraph sync --full` on the real vault and read the Graph health page. Large shifts in counts point to a parsing bug.
