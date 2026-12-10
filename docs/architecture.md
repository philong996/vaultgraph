# Architecture and code structure

The whole system: principles, components and how they interact, the feature functions every interface shares, and the repository layout. It builds on `project-plan.md` (phases) and `graph-design.md` (Neo4j schema). Phases 0–3 are built: the parser, sync into Neo4j, and the graph health and knowledge features. Phase 4 is built: chunks, embeddings, search, and missing link suggestions with their evaluation. The backend API, the web app, and the MCP server are built. This document describes only what is built; planned work is in `project-plan.md` and `feature-map.md`.

The results reach people and other programs through interfaces over the same code. Each has its own document:

| Interface | For | Runs on | Document |
| --- | --- | --- | --- |
| **CLI** (`vaultgraph`) | Ingestion only: parse the vault, sync it into Neo4j, embed. Results are read in the web app or the MCP server, not the CLI | the terminal | `cli.md` |
| **Backend API** (`vaultgraph serve`) | The JSON the web app reads | `127.0.0.1:8765` (`api.port`) | `backend.md` |
| **Web app** (`web/`) | Browsing and interacting with the results in a browser | `127.0.0.1:5173` | `frontend.md` (code), `ui-design.md` (pages) |
| **MCP server** (`vaultgraph mcp`) | Chat applications (Claude Desktop, Claude Code, other MCP clients) asking about the vault | `127.0.0.1:8766` (`mcp.port`), or stdio | `backend.md` |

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
| `analytics` | GDS algorithms on a temporary in-memory graph, streamed, nothing written: PageRank for hub notes | `graph` | | 3 |
| `api` | HTTP JSON API over the feature functions, on its own port; serves no HTML (`backend.md`) | feature functions | | UI |
| `web` | React web app on its own port: browse and filter the results, explore the hierarchy and a note's neighbourhood, search, suggested links (`frontend.md`, `ui-design.md`) | `api` | | UI |
| `mcp` | MCP server: the feature functions as tools for chat applications (`backend.md`) | feature functions | | UI, grows with 4–7 |
| `embed` | Chunker (one chunk per section, or per block in `chunking.split_by_block` sections), token counter, embedder interface and backends, chunk store, `search_chunks` | records, `graph` | `:Chunk` and `:Block` nodes, `Note.chunked_hash`, `Note.chunked_with` | 4 |
| `suggestions` | Phase 4: `missing_links.py`, read-only: unlinked pairs of similar notes from the stored chunk vectors, similar notes, and recall@k on the typed relations; `blocks.py`, read-only: each block of a Literature note beside the Evergreen notes that hold it, and the evaluation behind `blocks.min_score` | `graph`, `embed` | | 4 |
| `cli` | Command-line entry point for every component (`cli.md`) | | | 0 onward |

"UI" is not a phase in `project-plan.md`: the API, web app, and MCP server were built beside Phases 3 and 4, and each phase adds its endpoints, pages, and tools.

## How the components interact

```mermaid
flowchart TB
    subgraph Clients
        WEB[web app]
        CHAT[chat application]
        YOU[terminal]
    end

    subgraph Interfaces
        CLI[cli]
        API[api]
        MCP[mcp]
    end

    subgraph Write["Write path (CLI only)"]
        FLOW[flow: pipeline]
        SYNC[sync]
        EMB[embed: runner, chunker, store]
        VAULT[vault: scanner, parser]
    end

    subgraph Read["Read path (servers)"]
        RT[runtime]
        FF["feature functions:<br/>reports, analytics, notes, edges,<br/>paths, embed.search, suggestions"]
    end

    G[graph]
    N[(Neo4j)]
    V[(vault)]
    M[[embedding model]]

    YOU --> CLI
    WEB -->|"HTTP GET"| API
    CHAT -->|"MCP: HTTP or stdio"| MCP

    CLI --> FLOW
    CLI --> SYNC
    CLI --> EMB
    CLI -.starts.-> API
    CLI -.starts.-> MCP
    FLOW --> SYNC
    FLOW --> EMB
    SYNC --> VAULT
    EMB --> VAULT
    EMB --> M
    VAULT --> V
    SYNC -->|"write"| G
    EMB -->|"write"| G

    API --> RT
    MCP --> RT
    API --> FF
    MCP --> FF
    FF --> RT
    RT -->|"read-only client"| G
    RT --> M

    G --> N
```

`config` is left out: every component reads its settings from it.

- **Two paths, one gate to Neo4j.** The write path runs only from the CLI: `sync` scans and parses the vault and loads the domain graph; `embed` chunks the same notes, sends new text to the embedding model, and writes the chunks; `pipeline` (`flow`) runs both. The read path runs in the two servers. Both go through `graph`, the only code that talks to Neo4j, and through the `.cypher` files in `queries/`.
- **The servers hold a `Runtime`** (`backend.md`): the settings, a read-only `GraphClient`, the embedder loaded on the first search, and the caches by graph stamp. A route or a tool resolves its arguments, calls one feature function with what the `Runtime` holds, and returns the result. The feature functions don't know which interface called them.
- **Feature functions call each other only downward:** `reports` uses `analytics` (PageRank) and `suggestions` (the missing-link count in the summary); `suggestions` reads the stored vectors through `embed.store`; `paths` builds on `notes` and `edges`.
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
│   ├── analytics/              # P3: PageRank
│   │   └── hubs.py
│   ├── notes.py                # UI: note(), neighbourhood(), find_notes(), resolve_note(), note_edges()
│   ├── edges.py                # UI: edge_list()
│   ├── runtime.py              # UI: what the API and the MCP server hold: settings, read-only client, embedder, cache
│   ├── paths.py                # P3: explain_path(), the relationship explanation
│   ├── api/                    # UI: FastAPI app (layout in backend.md)
│   ├── mcp/                    # UI: MCP server (backend.md)
│   ├── embed/                  # P4: chunking + embeddings
│   │   ├── chunker.py          # ParsedNote → chunks (pure); blocks, link_keys, the chunking stamp
│   │   ├── tokens.py           # token counter over chunking.tokenizer
│   │   ├── embedder.py         # Backend protocol, Embedder (instruction, batching, checks, normalization)
│   │   ├── backends/           # make_embedder(); local.py (sentence-transformers)
│   │   ├── store.py            # chunk state, reuse, writes, sweep, model check, rebuild
│   │   ├── runner.py           # one `embed` run, output/embed-run.md
│   │   └── search.py           # search_chunks() feature function
│   └── suggestions/            # P4: read-only, from the stored chunk vectors
│       ├── missing_links.py    # similar notes, missing links, their evaluation
│       └── blocks.py           # note_blocks(), evaluate_blocks()
├── web/                        # UI: React app, TypeScript and Vite (layout in frontend.md)
├── scripts/                    # thin wrappers around the CLI (cli.md)
├── tests/
│   ├── fixtures/vault/         # P1: real sample notes
│   ├── expected/               # P1: expected ParsedNotes
│   ├── unit/                   # parser, resolver, rows, report rendering (no Neo4j)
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
| Web app | React, TypeScript, Vite, TanStack Query, `openapi-typescript`, Cytoscape.js |
| Tests | `pytest`, `testcontainers` (throwaway Neo4j with GDS); Vitest and React Testing Library for the web app |

## Adding a feature, end to end
1. **Query:** a `.cypher` file in `queries/<area>/`.
2. **Feature function:** in its component (`reports/`, `notes.py`, `suggestions/`, …), returning a Pydantic model. Unit-test the pure parts on hand-built rows.
3. **Route:** a `GET` in `api/routes/<area>.py` that calls the function; parameters with bounds (`limit: int = Query(20, ge=1, le=200)`). Integration-test status and shape with `TestClient` on the throwaway Neo4j (`backend.md`).
4. **MCP tool**, when a chat should reach it: a tool in `mcp/server.py` over the same function (`backend.md`).
5. **Types:** `npm run gen:api` in `web/`; commit `openapi.json` and `schema.ts`.
6. **Hook:** one function in `web/src/api/hooks.ts`.
7. **UI:** a tab page under `pages/<section>/` or a panel on the note page, built from the shared components (`frontend.md`); a Vitest test against a mocked response.
8. **Navigation:** a tab in the section of its feature-map group, at its place in the group's order (`sections.ts` and `App.tsx`), named as the feature map names it, with its count if the summary has one, shown only when `/api/health` says the data exists (`ui-design.md`, Navigation).
9. **Docs:** the endpoint in `backend.md`, the page in `ui-design.md`, and the function in Feature functions above.

## Testing
- **Unit tests** run the parser and resolver on `tests/fixtures/vault/` and compare with `tests/expected/`, and test row building and report rendering on hand-built records. They need no Neo4j and run in seconds.
- **Integration tests** (`make test-integration`) start a throwaway Neo4j with GDS, run `sync` on the fixture vault or a small vault built per test, and check node and edge counts and the feature queries. A second `sync` must report zero changes. Settings come only from the container, never from `.env`.
- **API and MCP tests** run on the same throwaway Neo4j (`backend.md`, Testing).
- **Web app tests** use Vitest against mocked API responses (`frontend.md`, Testing).
- **Real-vault check:** after each parser change, run `vaultgraph sync --full` on the real vault and read the Graph health page. Large shifts in counts point to a parsing bug.
