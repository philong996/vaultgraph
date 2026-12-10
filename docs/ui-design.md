# UI design: backend API and web app

How the browser UI reaches the vault graph: the backend API, the React web app, and how both grow with each phase in `project-plan.md`. It builds on `architecture.md` (principles, components, libraries) and `graph-design.md` (the Neo4j schema). The first build was finished on 2026-11-28; this document is the design that build and every later one follow.

## Goals
- **Browse what the pipeline already computes** without reading Markdown reports: graph health, the knowledge features, the hierarchy, a note and its neighbourhood, search.
- **Move between notes quickly.** Every note on every page is a link to its note page, and from there to Obsidian.
- **Act on findings later**, in one place: review suggestions, explore topics, ask questions. Accepting a suggestion is the only action that ever writes to the vault, and it happens here, where a person decides.
- **Stay cheap to extend.** A new feature should be one feature function, one endpoint, one hook, and one page or panel, each following an existing pattern.

## Non-goals
- A replacement for Obsidian. The app doesn't edit notes or render their Markdown; it links to them.
- Remote or multi-user use. No accounts, no network exposure.
- Running the pipeline. `sync`, `embed`, `pipeline`, and later `cluster` stay CLI commands. Suggested links need none: the API computes them from the stored vectors.

## Overview

```mermaid
flowchart LR
    subgraph Web["web app · 127.0.0.1:5173"]
        P[pages] --> H[hooks: TanStack Query]
        H --> C[typed client<br/>generated from OpenAPI]
    end
    subgraph Api["API · 127.0.0.1:8765"]
        A[FastAPI routes]
    end
    C -->|GET /api/*, CORS| A
    A --> F[feature functions<br/>reports, analytics, notes, embed.search,<br/>later suggestions, topics, qa]
    F --> G[graph client] --> N[(Neo4j)]
    F --> E[embedder, lazy] 
    F -.Phase 5+.-> L[LLM client]
    A -.Phase 7: POST accept.-> W[writeback] -.-> V[(vault)]
```

**Two processes on two ports.** `vaultgraph serve` (`make serve-api`) runs the JSON API on `127.0.0.1:8765`; the web app runs on its own server on `127.0.0.1:5173` (`make serve-web`, which runs `npm run dev`, or `npm run preview` for the built `web/dist/`) and calls the API directly at `VITE_API_URL`. The API serves no HTML, and allows browser requests only from the app's origins (`api.cors_origins`). Each side starts, restarts, and is developed on its own. The app talks only to the API; the API talks only to feature functions; feature functions talk to Neo4j only through `graph`.

| Process | Address | Started by | Configured in |
| --- | --- | --- | --- |
| Backend API | `http://127.0.0.1:8765` (Swagger UI at `/docs`) | `make serve-api` | `config.yaml`: `api.port`, `api.cors_origins` |
| Web app | `http://127.0.0.1:5173` | `make serve-web`, or `npm run preview` in `web/` for the build | `web/vite.config.ts` (port), `web/.env` (`VITE_API_URL`) |

Changing either port means changing both files. Both servers use fixed ports (`strictPort`), so a busy port is an error rather than a silent move that CORS would then reject.

## Design rules
1. **No feature logic in routes or pages.** A route parses parameters, calls one feature function, and returns its result as a response model. A page fetches, then lays out. Sorting and filtering of a loaded table are presentation and may live in the app.
2. **Read-only until Phase 7.** Every endpoint is `GET` until the review queue. After that, writes are a short, named list (see [Writes](#writes-phase-7)); nothing else changes state.
3. **The API never runs the pipeline.** A browser tab can't start a `sync`, an `embed`, or a Leiden run. The app shows when they last ran and what command to run.
4. **Paths in data, names on screen.** The API returns vault-relative paths; the app shows file names without `.md` and the full path only on the note page.
5. **One schema, both sides.** Pydantic response models define the OpenAPI schema; the app's TypeScript types are generated from it and committed. A changed field without regenerated types fails a test.
6. **Degrade, don't fail.** A missing piece (Neo4j down, GDS missing, no vector index, no LLM configured, no topics yet) is a clear message where its data would be, and the rest of the app keeps working.
7. **Local only.** Both servers listen on `127.0.0.1`. The API checks the `Host` header, allows CORS only for the app's origins, and from Phase 7 also checks the `Origin` header on writes.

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
    ├── suggestions.py    # Phase 4: similar notes, missing links, recall; Phase 7: review
    ├── topics.py         # Phase 5
    ├── paths.py          # the shortest paths between two notes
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
- **Lists** come back whole when they stay under about a thousand rows (every list in the vault today). Suggested links (about 3300 rows) also come back whole, so the browser can filter and count them; its table shows 50 rows a page (`DataTable`'s `pageSize`, the page in the URL as `page`, back to the first on a new filter or sort). A list that can grow well past that (stored suggestions, Q&A history) takes `limit` and a `cursor` and returns `{items, next_cursor}`.
- **Optional features** return a typed "unavailable" result in the body where the cause is expected (`{rows: [], error: "GDS is not installed in this Neo4j"}`), and an HTTP error where it isn't.
- **Status codes:** `400` for a rejected `Host` or `Origin`; `404` for an unknown note, suggestion, or topic; `409` for a write on stale data (Phase 7), and for a suggestion route before `embed` has built the vector index; `422` for bad parameters; `503` with a message when a dependency is unavailable (Neo4j, the model, the index, the LLM).
- **Errors** have one shape everywhere: `{"detail": "<message a person can act on>"}`, e.g. "no chunk_embedding index yet: run `vaultgraph embed` first".

### Response models
Each feature's records are Pydantic models that live beside the feature functions; `api/models.py` re-exports them for the routes and the OpenAPI schema, and the MCP server returns the same ones. Some knowledge features still return `dict` rows that the models validate; moving a feature to typed records is done when that feature is next touched. The knowledge summary, the hierarchy around one note, graph health, and the cached missing links are built in their feature modules, so a route only calls a function.

Shared shapes:

| Model | Fields | Used in |
| --- | --- | --- |
| `NoteRef` | `path`, `title`, `label`, `subtype` | every list that names a note |
| `EdgeGroup` | `type`, `notes: [NoteRef + count]` | note page, topic page |
| `Graph` | `nodes: [NoteRef + extra]`, `edges: [{source, type, target}]`, `truncated` | neighbourhood, hierarchy around a note, topic map |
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
- **CORS and an Origin check** on every non-`GET` request: `POST` joins `allow_methods` only for these endpoints, and the `Origin` must be one of `api.cors_origins`. With the `Host` check this blocks a page on another site from posting to the local server.
- **A custom header** (`X-Vaultgraph: 1`) required on writes, which a cross-site form can't send.
- **Writes go through `writeback` only.** Routes never open vault files; `writeback` writes one line, keeps the file's line endings, and refuses paths outside the included folders.
- **A dry-run setting** (`api.writeback: false` in `config.yaml`, the default until the queue has been tested on a copy of the vault) makes accept return what it would write without writing it.

## Frontend

### Layout
```
web/
├── package.json        # dev, build, preview, test, typecheck, gen:api
├── vite.config.ts      # dev and preview servers on 127.0.0.1:5173, strictPort; Vitest
├── .env                # VITE_API_URL=http://127.0.0.1:8765
├── openapi.json        # committed schema
└── src/
    ├── main.tsx        # router, QueryClient, fonts
    ├── App.tsx         # routes: sections and their tabs, note, health
    ├── sections.ts     # the sections (the feature map's groups), their questions, tabs, tab counts, old routes
    ├── names.ts        # file names, relation names, obsidian:// URLs, NFC case-folding
    ├── api/
    │   ├── schema.ts   # generated by openapi-typescript
    │   ├── client.ts   # typed fetch helpers, error shape, "API not running" message
    │   └── hooks.ts    # one hook per endpoint: useOrphans(), useNote(path), useSearch(q, mode), …
    ├── components/     # shared building blocks (below)
    ├── pages/          # one folder per section: home/, connect/, understand/, evaluate/, recall/, later act/; plus note/, health/
    └── styles.css      # CSS variables, light and dark themes
```

### Shared components
These carry most of the app; a new feature page is mostly a composition of them.

| Component | Does | First used |
| --- | --- | --- |
| `Layout` | Top bar (the feature map's groups, go-to-note box, status dot, refresh) and the current section's tab bar with counts | now |
| `NoteLink` | File name, its type as a short coloured tag (`LabelMark`: EVG, LIT, REF, ART; the full type on hover), link to the note page, "open in Obsidian" (`obsidian://open?vault=…&file=…`) | now |
| `DataTable` | Sort by column, text filter, row count, toggles; state in the URL so a view can be bookmarked | now |
| `Tree` | Collapsible nested list with a relation marker per child | now (hierarchy) |
| `GraphView` | Cytoscape.js over a `Graph` model: colors by label, typed edges labeled, click opens a note, truncated notice | now (neighbourhood) |
| Search hit (in `pages/search/`) | A chunk's note, heading path, excerpt with highlights, score; becomes a shared `ChunkCard` when Ask needs it | now (search) |
| `QueryState` / `ErrorBox` | Loading, or the API's message and, where it applies, the command that fixes it | now |
| `Toggle` | A checkbox kept in the URL, e.g. "show empty notes" | now |
| `Markdown` | Basic Markdown of a passage: bullets, numbers, tasks, quotes, fenced code, bold, italic, strikethrough, highlight, code, wikilinks, embeds, links; each line indented by its nesting, a wrapped line continuing under its own text | Reading gap blocks |
| `Dialog` | A modal window (Escape, ✕, or a click outside closes it); `wide` for long content | Evaluate windows |
| `ReviewCard` | Both notes, the proposed relation, confidence, method, evidence from both sides, accept / edit / reject | Phase 7 (read-only in Phase 4) |
| `AnswerView` | Streamed answer with inline wikilink citations, sources panel | Phase 6 |

### Data
- **TanStack Query** for every request. Keys follow the endpoint and parameters (`['note', path]`). `staleTime` is 5 minutes; the header's Refresh button invalidates everything after a CLI run.
- **A request that can't reach the API** shows "The API is not running at <VITE_API_URL>: run `make serve-api`" where the data would be.
- **No client state store.** Page state that matters (filters, sort, search query, selected tab) lives in the URL; the rest is component state.
- **Writes (Phase 7)** are TanStack mutations that update the suggestion in the cache, then invalidate the queue counts. A `409` shows the stale notice and removes the card.

### Navigation
**The top bar is the feature map.** Its sections are the groups of `feature-map.md`, in the same order (Connect, Understand, Evaluate, Recall, Act), after Home; each tab is one feature of that group, named as the feature map names it and in its order. A feature is found where the feature map puts it, the UI needs no grouping of its own, and a new feature has an obvious place.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ vaultgraph  Home  Graph health  Connect  Understand  Evaluate  Recall  [go to…] ● ⟳ │
├──────────────────────────────────────────────────────────────────────────────┤
│ Reading gap 156 │ Most-wanted 796 │ Orphans 156 │ Open questions 20          │
├──────────────────────────────────────────────────────────────────────────────┤
│                              (tab content)                                   │
└──────────────────────────────────────────────────────────────────────────────┘
```

| Section (feature map group) | Question | Tabs now | Tabs later, in the feature map's order |
| --- | --- | --- | --- |
| **Home** `/` | Is the graph healthy, and what needs attention? | One page: health strip, a card for Connect, Understand, and Evaluate, the Recall search box | "This week" card from the weekly report (5+) |
| **Connect** `/connect/…` | Which relationships are not written yet? | Suggested links (unlinked pairs of similar notes), Logical inference (the rule candidates) | Typed relations, Cross-domain analogies, Contradictions (7), each listing the suggestions of its method |
| **Understand** `/understand/…` | What is the shape of my knowledge? | Hub notes, Hierarchy, Relationship explanation (the paths between two notes) | Topics, with the topic map as a view, and Bridge notes, before them (5) |
| **Evaluate** `/evaluate/…` | Where is my knowledge strong or weak? | Reading gap, Most-wanted, Orphans, Open questions | Topic depth, first, with the knowledge gaps between topics as a view (5); Self-quiz, last (7) |
| **Recall** `/recall/…` | What do my notes say about this? | Search (by meaning or by words, the retrieval step of Q&A) | Local Q&A (6); Global Q&A, Position summary, Timeline (7) |
| **Act** `/act/…` | What should I do next? | none yet: the section appears with its first feature | Review queue (7), Weekly report (5+), Next actions, Bridge note drafts |

The feature map's MCP tools are not a page; they are the MCP server (`architecture.md`).

**Graph health** (`/health`) sits in the top bar between Home and Connect, as one page with no tabs; the status dot and the Home health strip link to it too. It is not a feature map group: it checks the graph every feature reads. The vector index's chunk count is listed under Totals, beside notes and edges.

Outside the top bar, reached by links: **Note** (`/note?path=`, from every note name, the go-to-note box, and search results), and **Notes** (`/notes?…`, from the Graph health metrics: the note total, empty notes, the vector index, each type and subtype). Notes lists every note (`GET /api/notes/all`) with its type, subtype, words, notes linked in and out, typed edges, unresolved links, chunks, and modified date. Its filters (type, subtype, tag, and yes/no for empty, linked, typed relations, unresolved links, embedded) live in the URL and are defined once in `web/src/noteFilters.ts`, so any page can link to a slice with `notesUrl()`; a new filter is one entry there. `linked=no` is the same set as Evaluate › Orphans. **Edges** (`/edges?…`, from Graph health's edge total and each edge type, a note page's "All N out" and "All N in", and the Notes page's In and Out numbers) lists every note-to-note edge (`GET /api/edges/all`): from, relation, to, where it is written, and the evidence line; filters for relation, kind (plain link, typed relation, frontmatter), the type and subtype of each end, where it is written, "also typed" (a plain link beside a typed edge), and one note at either or one end, shown as a removable chip (`edgeFilters.ts`). Both pages share `listFilters.ts` and `FilterBar`, so a third list page is a set of `FilterDef`s and its columns.

Rules:
- **A section route without a tab** redirects to its first tab. A section with one tab shows no tab bar.
- **Tab labels carry their count**, the non-empty count where a tab hides empty notes by default, so the number matches what the tab shows first.
- **The tab, its sort, its filter, and its toggles are in the URL**, so a filtered view can be bookmarked and Back works.
- **One tab per feature, as the feature map lists it.** Two features share a tab only when one is a view of the other (the topic map inside Topics, the gaps between topics inside Topic depth). A new group in the feature map is a new section; nothing else is.
- **Tabs and sections appear when their data exists:** Topics once a Leiden run has written topics, Act with its first feature. `/api/health` reports which are available. The exception is a built feature that only waits for `embed`: Suggested links is always shown, with no count and a "run `vaultgraph embed`" message until the vector index exists.
- **Old routes redirect:** the routes from before the sections followed the feature map (`/gaps/…`, `/structure/…`, `/connections/…`, `/search`) go to their new place with their query, so bookmarks keep working (`MOVED` in `sections.ts`).
- **The note page's breadcrumb** names the section and tab the note was opened from ("Evaluate › Orphans"), so the way back is one click.

### Visual design
- **Dense and calm.** This is a working tool over ~1200 notes: tables, small type, little decoration, no shadows or card grids. One accent, a deep moss (`#2E6A58` light, `#7FC1AA` dark), on a pale lichen-grey page; label colors (Evergreen green, Literature ink blue, Reference ochre, Artifact plum) are the only other colors, and the same everywhere: dots beside note names, badges, graph nodes, later topic charts.
- **One bold element:** each section's question, set large on Home, with its tab counts under it. Everything else stays quiet.
- **Light and dark** through CSS variables and `prefers-color-scheme`.
- **Text in both languages.** Note names are Vietnamese and English. The one typeface is Be Vietnam Pro (bundled through `@fontsource`, no network at run time), drawn for Vietnamese diacritics, with tabular numbers. Every search box (go-to-note, table filters, the Hierarchy filter, Words search) matches each word of the query, in any order, with or without accents (`plain()` in `text.py` and `names.ts`: "tham ai" finds "Tham ái", "duong" finds "Đường"); Words mode highlights the matches the same way.
- No component library. Plain CSS keeps the bundle small and the app easy to restyle.

## The note page as the hub
Every feature eventually says something about a single note, so the note page grows a panel per phase instead of each feature getting its own detail page.

| Panel | Shows | Phase |
| --- | --- | --- |
| Header | Title, label, subtype, path, words, chunks, mtime, open in Obsidian; for a note with blocks (Literature), "Review N blocks", opening them on Reading gap | now |
| Properties | Aliases, tags, entity properties (only those the note has: nulls and empty lists, such as an event's `years` on a person, are left out) | now |
| Edges | Out and in, grouped by type, `LINKS_TO` last; each panel a fixed height that scrolls inside, the type headers pinned | now |
| Unresolved links | Targets, with how many notes want each | now |
| Hierarchy | Ancestors and children | now |
| Similar notes | Nearest notes by chunk vectors, unlinked ones marked; links to the note's missing links. Directly above Neighbourhood | now |
| Neighbourhood | `GraphView`, 1 or 2 hops, with a key of the type tags for its node colours | now |
| Suggestions | Pending suggestions from or to this note, as `ReviewCard`s | 7 |
| Topic | Its topic, bridge score, the other topics it connects | 5 |
| Ask about this note | A question box scoped to the note and its neighbours | 6 |

Each panel is its own component and its own request, so a slow or unavailable one (no topics yet, no LLM) doesn't hold up the rest.

## How each phase extends the UI

| Phase | Backend | Frontend |
| --- | --- | --- |
| **UI (built)** | Health, graph health, knowledge summary and features, note, neighbourhood, find notes, search (vector and text) | Home; Connect › Logical inference; Understand › Hub notes, Hierarchy; Evaluate › Reading gap, Most-wanted, Orphans, Open questions; Recall › Search; Note; Graph health |
| **Relationship explanation (built)** | `GET /api/path?a=&b=&hops=` → `PathExplanation`: the distance (up to `paths.search_hops`, 12), the shortest paths over every edge up to `hops` (default `paths.max_hops`), typed-richest first, at most `paths.max_paths` with the rest counted, a typed-only path when it isn't among them, and whether each end has links; each step lists its edges with their direction and evidence (`paths.py`, `queries/paths/`) | Understand › Relationship explanation (`/understand/relationship?a=&b=&hops=`): two note boxes (`NoteSearchBox`, split out of the header's go-to-note box) with a swap button, a length select, one row per path read left to right (typed steps in the accent, an arrow for each edge's direction) opening to each step's evidence; "They are N steps apart" with a button to show them; "No chain of links joins them", naming an end with no links, with a link to compare their text in the Suggested links pair window. Linked from a "How is this related to…" box in the note page's Neighbourhood header, the pair window ("How are they connected?"), and the Understand card on Home |
| **4: missing links (built)** | `GET /api/note/similar?path=`; `GET /api/suggestions/missing-links`, the whole list (a few thousand rows), filtered in the browser; one pair in full as `GET /api/suggestions/pair?a=&b=` (every chunk of A against every chunk of B; the notes linked to both, each with its links to A and B as written, source to target, a typed link shown once rather than with its `LINKS_TO`); the recall@k evaluation as `GET /api/eval/missing-links`. All three `409` before `embed`; the list and the evaluation are cached until a sync or embed changes the graph | Similar notes panel (linked or not; "duplicate?" at the same `duplicate_score` as the list); Connect › Suggested links tab (route `/connect/missing-links`; filters in `missingLinkFilters.ts`, with a box to type a note into, matching either end of a pair), read-only, with a Details window per pair (a "Copy link" button beside each note's name) (open pair in the URL as `detail_a`/`detail_b`; the Similar notes panel opens it too with Compare); the evaluation in a window opened from Suggested links ("Evaluate the suggestions", `?evaluate=1`), fetched only when opened |
| **Blocks (built)** | `GET /api/note/blocks?path=` → `NoteBlocks`: each block of the note with its state, the `blocks.to` notes it links, and up to `blocks.matches` others scoring `blocks.min_match_score` or more, `applies` false for a note of another entity; `GET /api/eval/blocks` → `BlocksEval`: on blocks linked to one note, that note's rank among the nearest (recall@1, @3), the linked and best-other score spreads, how many unlinked blocks are similar at `min_score`. Both `409` before `embed`; the evaluation is cached until the graph changes. `reading-gap` rows gain `blocks` and `linked_blocks`, and the list keeps every Literature note with blocks | Evaluate › Reading gap: Blocks and Linked columns; filters (`readingGapFilters.ts`, in the URL) for Progress (not started, no blocks, no block linked, some blocks linked, every block linked), Subtype, and Status, in place of a "Show not started" toggle; 50 rows a page, the page in the URL (a new filter starts again at page 1); a row's Blocks count opens the note's blocks in a wide window (`?review=<path>`, the state shown as `&state=`; the note page's "Review N blocks" links there). Each block is a row: its text on the left as basic Markdown (`Markdown`), four lines and "Show all", on the right its state and the notes that hold it, a link and a score each, with a "Passage" button per note for the heading and excerpt behind its score; counts per state filter the rows; headings group them. "Evaluate the block matching" (`?evaluate=1`) is a window fetched only when opened. The section count is every row on the list, as the page shows it unfiltered |
| **5: clusters** | `GET /api/topics`, `GET /api/topic?uid=` (members, summary, depth score, bridge notes), `GET /api/topics/map` as a `Graph` of topics | Understand › Topics tab: the topic map in `GraphView` sized by member count, a table of topics; Understand › Bridge notes tab; Evaluate › Topic depth tab with the gaps between topics; topic page with members, bridges, and links to neighbouring topics; topic badge on notes |
| **6: Q&A** | `GET /api/ask` and `GET /api/ask/stream` (SSE), with the golden-question set at `GET /api/eval/qa` | Recall › Local Q&A tab with `AnswerView`; sources as `ChunkCard`s; Ask panel on the note page |
| **7: agents** | Review writes (above); typed-relation inference, contradictions, analogies as more suggestion `method`s; global Q&A as an Ask mode | Act › Review queue: keyboard-first (`a` accept, `r` reject, `e` edit relation, `j`/`k` next/previous), filters by method, relation, confidence, over every suggestion; Connect › Typed relations, Cross-domain analogies, Contradictions list the suggestions of each method; Recall › Global Q&A, Position summary, Timeline; Evaluate › Self-quiz |
| **5+: report** | `GET /api/report`: the weekly knowledge report's sections (new topics, top gaps, stubs to write, bridge opportunities, next actions) | Act › Weekly report and Next actions, with a "This week" card on Home; next actions link to the note, the most-wanted entry, or the suggestion they refer to |

The MCP server (`architecture.md`) wraps the same feature functions; nothing in this document is specific to the browser except the pages.

## Adding a feature, end to end
1. **Query:** a `.cypher` file in `queries/<area>/`.
2. **Feature function:** in its component (`reports/`, `notes.py`, `suggestions/`, `topics/`, …), returning a Pydantic model. Unit-test the pure parts on hand-built rows.
3. **Route:** a `GET` in `api/routes/<area>.py` that calls the function; parameters with bounds (`limit: int = Query(20, ge=1, le=200)`). Integration-test status and shape with `TestClient` on the throwaway Neo4j.
4. **Types:** `npm run gen:api` in `web/`; commit `openapi.json` and `schema.ts`.
5. **Hook:** one function in `api/hooks.ts`.
6. **UI:** a tab page under `pages/<section>/` or a panel on the note page, built from the shared components; a Vitest test against a mocked response.
7. **Navigation:** a tab in the section of its feature-map group, at its place in the group's order (`sections.ts` and `App.tsx`), named as the feature map names it, with its count if the summary has one, shown only when `/api/health` says the data exists.
8. **Docs:** the endpoint and page in the phase's spec; this document only when a convention changes.

## Testing
| Layer | How |
| --- | --- |
| Feature functions | Unit tests on rows; integration tests on the fixture vault |
| API | `TestClient` without Neo4j: `Host` check, CORS for the app's origin only, `503` with CORS headers, GET-only routes. `TestClient` against the throwaway Neo4j: every endpoint's status and shape, `404`, Vietnamese title lookup, both search modes. From Phase 7, the `Origin` check on writes |
| Schema drift | A unit test compares `create_app().openapi()` with `web/openapi.json`; `tsc --noEmit` checks the app against `schema.ts` |
| App | Vitest and React Testing Library on mocked responses typed from `schema.ts` |
| Writes (Phase 7) | `writeback` on a temporary copy of the fixture vault: the written line, a stale `409`, the dry-run setting, a path outside the included folders refused |
| By hand | The Home and Graph health counts against the sync report (`output/sync-run.md`) and a Cypher count in Neo4j after each sync change |

## Open questions
- **Book chapters in graph views:** collapse a book's chapters into one node, or leave the node limit to bound them.
- **Note text in the app:** whether the note page shows the cleaned kept sections (from the chunks), so a note can be read without switching to Obsidian.
- **Review in Obsidian too:** `feature-map.md` mentions an Obsidian Base listing suggestions. If both exist, the web queue stays the only writer and the Base is a read-only view.
