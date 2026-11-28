# UI design: backend API and web app

How the browser UI reaches the vault graph: the backend API, the React web app, and how both grow with each phase in `project-plan.md`. It builds on `architecture.md` (principles, components, libraries) and `graph-design.md` (the Neo4j schema). The first build is specified in `specs/04-web-ui/spec.md`; this document is the design that build and every later one follow.

## Goals
- **Browse what the pipeline already computes** without reading Markdown reports: graph health, the knowledge features, the hierarchy, a note and its neighbourhood, search.
- **Move between notes quickly.** Every note on every page is a link to its note page, and from there to Obsidian.
- **Act on findings later**, in one place: review suggestions, explore topics, ask questions. Accepting a suggestion is the only action that ever writes to the vault, and it happens here, where a person decides.
- **Stay cheap to extend.** A new feature should be one feature function, one endpoint, one hook, and one page or panel, each following an existing pattern.

## Non-goals
- A replacement for Obsidian. The app doesn't edit notes or render their Markdown; it links to them.
- Remote or multi-user use. No accounts, no network exposure.
- Running the pipeline. `sync`, `embed`, `pipeline`, `cluster`, and `suggest` stay CLI commands.

## Overview

```mermaid
flowchart LR
    subgraph Browser
        P[pages] --> H[hooks: TanStack Query]
        H --> C[typed client<br/>generated from OpenAPI]
    end
    C -->|GET /api/*| A[FastAPI routes]
    A --> F[feature functions<br/>reports, analytics, notes, embed.search,<br/>later suggestions, topics, qa]
    F --> G[graph client] --> N[(Neo4j)]
    F --> E[embedder, lazy] 
    F -.Phase 5+.-> L[LLM client]
    A -.Phase 7: POST accept.-> W[writeback] -.-> V[(vault)]
    A -->|/| S[static web/dist]
```

One process (`vaultgraph serve`) serves both the JSON at `/api/` and the built app at `/`, on `127.0.0.1`. The app talks only to the API; the API talks only to feature functions; feature functions talk to Neo4j only through `graph`.

## Design rules
1. **No feature logic in routes or pages.** A route parses parameters, calls one feature function, and returns its result as a response model. A page fetches, then lays out. Sorting and filtering of a loaded table are presentation and may live in the app.
2. **Read-only until Phase 7.** Every endpoint is `GET` until the review queue. After that, writes are a short, named list (see [Writes](#writes-phase-7)); nothing else changes state.
3. **The API never runs the pipeline.** A browser tab can't start a `sync`, an `embed`, or a Leiden run. The app shows when they last ran and what command to run.
4. **Paths in data, names on screen.** The API returns vault-relative paths; the app shows file names without `.md` and the full path only on the note page.
5. **One schema, both sides.** Pydantic response models define the OpenAPI schema; the app's TypeScript types are generated from it and committed. A changed field without regenerated types fails a test.
6. **Degrade, don't fail.** A missing piece (Neo4j down, GDS missing, no vector index, no LLM configured, no topics yet) is a clear message where its data would be, and the rest of the app keeps working.
7. **Local only.** Listen on `127.0.0.1`, check the `Host` header, and from Phase 7 also the `Origin` header on writes.

## Backend

### Layout
```
src/vaultgraph/api/
├── app.py         # create_app(settings): lifespan, middleware, error handlers, routers, static files
├── deps.py        # shared dependencies: graph client, embedder, later LLM client
├── models.py      # response models (split into models/ when it grows)
├── openapi.py     # `python -m vaultgraph.api.openapi` prints the schema
└── routes/        # one router per area, mounted under /api
    ├── health.py         # now
    ├── graph_health.py   # now
    ├── knowledge.py      # now
    ├── notes.py          # now
    ├── search.py         # now
    ├── suggestions.py    # Phase 4 (read), Phase 7 (review)
    ├── topics.py         # Phase 5
    ├── paths.py          # explain_path, any time
    └── ask.py            # Phase 6
```

### Process and resources
| Resource | Lifetime | Notes |
| --- | --- | --- |
| Neo4j driver (`GraphClient`) | Process; opened in the lifespan | Thread-safe. A failed connection at startup doesn't stop the server. |
| Embedder | Created on the first request that needs it, then kept | Guarded by a lock so two first requests load the model once. Needs the `embed` extra. |
| LLM client (Phase 5+) | Created on first use, then kept | Behind the `llm` interface; local or API. |
| GDS projections | Per request, always dropped in `finally` | As `analytics/hubs.py` does today. |

FastAPI runs plain `def` routes in a thread pool, so a slow query or a model load doesn't block other requests. Routes stay `def` (not `async def`) because the Neo4j driver and the embedder are synchronous.

### Endpoint conventions
- **Paths** are nouns under `/api/`, grouped by area: `/api/knowledge/orphans`, `/api/suggestions`, `/api/topics/{uid}`.
- **A note is named by a query parameter**, `?path=<vault path>`, never a URL segment, because vault paths contain `/`, spaces, and Vietnamese characters.
- **Lists** come back whole when they stay under about a thousand rows (every list in the vault today). A list that can grow past that (suggestions, Q&A history) takes `limit` and a `cursor` and returns `{items, next_cursor}`.
- **Optional features** return a typed "unavailable" result in the body where the cause is expected (`{rows: [], error: "GDS is not installed in this Neo4j"}`), and an HTTP error where it isn't.
- **Status codes:** `400` for a rejected `Host` or `Origin`; `404` for an unknown note, suggestion, or topic; `409` for a write on stale data (Phase 7); `422` for bad parameters; `503` with a message when a dependency is unavailable (Neo4j, the model, the index, the LLM).
- **Errors** have one shape everywhere: `{"detail": "<message a person can act on>"}`, e.g. "no chunk_embedding index yet: run `vaultgraph embed` first".

### Response models
Each feature's records are Pydantic models. Today the feature functions return `dict` rows and `api/models.py` validates them; the target is that the models live beside the feature functions and the CLI's Markdown renderers, the API, and the MCP server all use the same ones. Moving a feature to typed records is done when that feature is next touched.

Shared shapes:

| Model | Fields | Used in |
| --- | --- | --- |
| `NoteRef` | `path`, `title`, `label`, `subtype` | every list that names a note |
| `EdgeGroup` | `type`, `notes: [NoteRef + count]` | note page, topic page |
| `Graph` | `nodes: [NoteRef + extra]`, `edges: [{source, type, target}]`, `truncated` | neighbourhood, hierarchy around a note, topic map, explain path |
| `ChunkHit` | `path`, `uid`, `heading_path`, `text`, `score` | search, Ask citations, suggestion evidence |
| `Unavailable` | `error` | any optional feature |

Reusing `Graph` for every graph view keeps one graph component in the app.

### Long-running requests
Most requests finish in well under a second on this vault. Two kinds don't:

- **First vector search** (model load, several seconds): a normal request; the app shows a loading message after one second.
- **Ask and other LLM answers** (Phase 6+, seconds to a minute): streamed with Server-Sent Events from `GET /api/ask/stream?q=…`. Events: `retrieval` (the chunks and notes found), `token` (answer text), `citations`, `done`, `error`. The retrieval step arrives first, so the sources show before the answer is written. A plain `GET /api/ask?q=…` returns the finished answer, for tests and the MCP server.

No job queue: anything slower than an answer (Leiden, suggestion generation, re-embedding) stays a CLI command.

### Writes (Phase 7)
The review queue is the only writer. Its endpoints:

| Endpoint | Does |
| --- | --- |
| `POST /api/suggestions/{uid}/accept` | Re-read both notes; if either `body_hash` differs from the suggestion's, mark it `stale` and return `409`. Otherwise `writeback` appends `(relation:: [[X]])` to the source note, the suggestion becomes `accepted`, and the response says to run `sync` to load the new edge. |
| `POST /api/suggestions/{uid}/reject` | Mark `rejected` with `reviewed_at`; kept to tune thresholds and to stop the pair being suggested again. |
| `POST /api/suggestions/{uid}/edit-accept` | Accept with a different relation from the vocabulary. |

Safeguards:
- **Origin check** on every non-`GET` request: the `Origin` must be the app's own origin. With the `Host` check this blocks a page on another site from posting to the local server.
- **A custom header** (`X-Vaultgraph: 1`) required on writes, which a cross-site form can't send.
- **Writes go through `writeback` only.** Routes never open vault files; `writeback` writes one line, keeps the file's line endings, and refuses paths outside the included folders.
- **A dry-run setting** (`api.writeback: false` in `config.yaml`, the default until the queue has been tested on a copy of the vault) makes accept return what it would write without writing it.

## Frontend

### Layout
```
web/
├── package.json        # dev, build, test, typecheck, gen:api
├── vite.config.ts      # dev proxy: /api → http://127.0.0.1:<api.port>, changeOrigin for the Host check
├── openapi.json        # committed schema
└── src/
    ├── main.tsx        # router, QueryClient, theme
    ├── api/
    │   ├── schema.ts   # generated by openapi-typescript
    │   ├── client.ts   # typed fetch helpers, error shape
    │   └── hooks.ts    # one hook per endpoint: useOrphans(), useNote(path), useSearch(q, mode), …
    ├── components/     # shared building blocks (below)
    ├── pages/          # one folder per area, matching the API routers
    └── styles.css      # CSS variables, light and dark themes
```

### Shared components
These carry most of the app; a new feature page is mostly a composition of them.

| Component | Does | First used |
| --- | --- | --- |
| `Layout` | Header (go-to-note box, status dot, refresh), sidebar with counts | now |
| `NoteLink` | File name, label badge, link to the note page, "open in Obsidian" (`obsidian://open?vault=…&file=…`) | now |
| `DataTable` | Sort by column, text filter, row count, toggles; state in the URL so a view can be bookmarked | now |
| `Tree` | Collapsible nested list with a relation marker per child | now (hierarchy) |
| `GraphView` | Cytoscape.js over a `Graph` model: colors by label, typed edges labeled, click opens a note, truncated notice | now (neighbourhood) |
| `ChunkCard` | A chunk's note, heading path, excerpt with highlights, score | now (search) |
| `Unavailable` / `ErrorBox` | The API's message and, where it applies, the command that fixes it | now |
| `ReviewCard` | Both notes, the proposed relation, confidence, method, evidence from both sides, accept / edit / reject | Phase 7 (read-only in Phase 4) |
| `AnswerView` | Streamed answer with inline wikilink citations, sources panel | Phase 6 |

### Data
- **TanStack Query** for every request. Keys follow the endpoint and parameters (`['note', path]`). `staleTime` is 5 minutes; the header's Refresh button invalidates everything after a CLI run.
- **No client state store.** Page state that matters (filters, sort, search query, selected tab) lives in the URL; the rest is component state.
- **Writes (Phase 7)** are TanStack mutations that update the suggestion in the cache, then invalidate the queue counts. A `409` shows the stale notice and removes the card.

### Navigation

| Area | Routes | Phase |
| --- | --- | --- |
| Overview | `/` | now |
| Knowledge | `/most-wanted`, `/orphans`, `/reading-gap`, `/open-questions`, `/hubs`, `/rules`, `/hierarchy` | now |
| Notes | `/note?path=` | now, grows each phase |
| Search | `/search?q=&mode=` | now |
| Paths | `/path?from=&to=` | when `explain_path` is built |
| Suggestions | `/suggestions?status=&method=&relation=` | 4 (list), 7 (review) |
| Topics | `/topics`, `/topic?uid=` | 5 |
| Ask | `/ask?q=` | 6 |
| Report | `/report` | 5+ (weekly knowledge report) |

The sidebar shows only areas whose data exists: Topics appears once a Leiden run has written topics, Suggestions once any exist. `/api/health` reports which are available.

### Visual design
- **Dense and calm.** This is a working tool over ~1200 notes: tables, small type, little decoration. One accent color; label colors (Evergreen, Literature, Reference, Artifact) are the only other colors, and the same everywhere: badges, graph nodes, topic charts.
- **Light and dark** through CSS variables and `prefers-color-scheme`.
- **Text in both languages.** Note names are Vietnamese and English; fonts must cover Vietnamese diacritics, and filters compare NFC, case-folded text, as `title_key` does.
- No component library. Plain CSS keeps the bundle small and the app easy to restyle.

## The note page as the hub
Every feature eventually says something about a single note, so the note page grows a panel per phase instead of each feature getting its own detail page.

| Panel | Shows | Phase |
| --- | --- | --- |
| Header | Title, label, subtype, path, words, chunks, mtime, open in Obsidian | now |
| Properties | Aliases, tags, entity properties | now |
| Edges | Out and in, grouped by type, `LINKS_TO` last | now |
| Unresolved links | Targets, with how many notes want each | now |
| Hierarchy | Ancestors and children | now |
| Neighbourhood | `GraphView`, 1 or 2 hops | now |
| Similar notes | Nearest notes by chunk vectors, unlinked ones marked | 4 |
| Suggestions | Pending suggestions from or to this note, as `ReviewCard`s | 4 (read), 7 (review) |
| Topic | Its topic, bridge score, the other topics it connects | 5 |
| Ask about this note | A question box scoped to the note and its neighbours | 6 |

Each panel is its own component and its own request, so a slow or unavailable one (no topics yet, no LLM) doesn't hold up the rest.

## How each phase extends the UI

| Phase | Backend | Frontend |
| --- | --- | --- |
| **UI (now)** | Health, graph health, knowledge summary and features, note, neighbourhood, find notes, search (vector and text) | Overview, feature tables, Hierarchy, Note, Search |
| **Any time** | `GET /api/path?from=&to=`: shortest typed path (query in `graph-design.md`) as a `Graph` | Path page: two go-to-note boxes and the path drawn left to right; a "how is this related to…" box on the note page |
| **4: missing links** | `GET /api/note/similar?path=`; `GET /api/suggestions` with filters and paging; the recall@k evaluation as `GET /api/eval/latest` | Similar notes panel; Suggestions page, read-only; an evaluation card on the Overview |
| **5: clusters** | `GET /api/topics`, `GET /api/topic?uid=` (members, summary, depth score, bridge notes), `GET /api/topics/map` as a `Graph` of topics | Topics page: the topic map in `GraphView` sized by member count, a table of topics with depth scores; topic page with members, bridges, and links to neighbouring topics; topic badge on notes |
| **6: Q&A** | `GET /api/ask` and `GET /api/ask/stream` (SSE), with the golden-question set at `GET /api/eval/qa` | Ask page with `AnswerView`; sources as `ChunkCard`s; Ask panel on the note page |
| **7: agents** | Review writes (above); typed-relation inference, contradictions, analogies as more suggestion `method`s; global Q&A as an Ask mode | Review queue: keyboard-first (`a` accept, `r` reject, `e` edit relation, `j`/`k` next/previous), filters by method, relation, confidence; contradictions and analogies as filtered views of the queue |
| **5+: report** | `GET /api/report`: the weekly knowledge report's sections (new topics, top gaps, stubs to write, bridge opportunities, next actions) | Report page; next actions link to the note, the most-wanted entry, or the suggestion they refer to |

The MCP server (`architecture.md`) wraps the same feature functions; nothing in this document is specific to the browser except the pages.

## Adding a feature, end to end
1. **Query:** a `.cypher` file in `queries/<area>/`.
2. **Feature function:** in its component (`reports/`, `notes.py`, `suggestions/`, `topics/`, …), returning a Pydantic model. Unit-test the pure parts on hand-built rows.
3. **Route:** a `GET` in `api/routes/<area>.py` that calls the function; parameters with bounds (`limit: int = Query(20, ge=1, le=200)`). Integration-test status and shape with `TestClient` on the throwaway Neo4j.
4. **Types:** `npm run gen:api` in `web/`; commit `openapi.json` and `schema.ts`.
5. **Hook:** one function in `api/hooks.ts`.
6. **UI:** a page under `pages/<area>/` or a panel on the note page, built from the shared components; a Vitest test against a mocked response.
7. **Navigation:** a sidebar entry or a link from an existing page, shown only when `/api/health` says the data exists.
8. **Docs:** the endpoint and page in the phase's spec; this document only when a convention changes.

## Testing
| Layer | How |
| --- | --- |
| Feature functions | Unit tests on rows; integration tests on the fixture vault |
| API | `TestClient` against the throwaway Neo4j: status, shape, `404`/`422`/`503`, `Host` (and from Phase 7 `Origin`) checks |
| Schema drift | A unit test compares `create_app().openapi()` with `web/openapi.json`; `tsc --noEmit` checks the app against `schema.ts` |
| App | Vitest and React Testing Library on mocked responses typed from `schema.ts` |
| Writes (Phase 7) | `writeback` on a temporary copy of the fixture vault: the written line, a stale `409`, the dry-run setting, a path outside the included folders refused |
| By hand | The Overview counts against `graph-health.md` and `knowledge.md` after each sync change |

## Open questions
- **Typed records first?** Moving the feature functions to Pydantic models before the MCP server would give the CLI, API, and MCP one set of records; the first UI build can validate dict rows in the API instead.
- **Book chapters in graph views:** collapse a book's chapters into one node, or leave the node limit to bound them.
- **Note text in the app:** whether the note page shows the cleaned kept sections (from the chunks), so a note can be read without switching to Obsidian.
- **Review in Obsidian too:** `feature-map.md` mentions an Obsidian Base listing suggestions. If both exist, the web queue stays the only writer and the Base is a read-only view.
