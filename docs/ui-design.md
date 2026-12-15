# UI design: the web app

What the web app shows and how a person moves through it: the sections and tabs, the pages, and the note page. The app's code (layout, data layer, shared components) is in `frontend.md`; the API it reads is in `backend.md`. The first build was finished on 2026-11-28; this document is the design that build and every later one follow.

## Goals
- **Browse what the pipeline already computes** without reading Markdown reports: graph health, the knowledge features, the hierarchy, a note and its neighbourhood, search.
- **Move between notes quickly.** Every note on every page is a link to its note page, and from there to Obsidian.
- **Stay cheap to extend.** A new feature should be one feature function, one endpoint, one hook, and one page or panel, each following an existing pattern (`architecture.md`, Adding a feature).

## Non-goals
- A replacement for Obsidian. The app doesn't edit notes; it shows passages and links to the notes.
- Remote or multi-user use. No accounts, no network exposure.
- Running the pipeline. `sync`, `embed`, and `pipeline` stay CLI commands (`cli.md`); the app shows when they last ran and what command to run. Topic clusters, hub notes, and suggested links need none: the API computes them when they are read.

## Design rules
1. **Names on screen, paths in data.** The app shows file names without `.md`; the full path only on the note page.
2. **Degrade, don't fail.** A missing piece (Neo4j down, GDS missing, no vector index) is a clear message where its data would be, with the command that fixes it, and the rest of the app keeps working.
3. **Every view can be bookmarked.** The tab, its sort, its filters, its page, and an open window live in the URL, so Back works.

## Navigation
**The top bar is the feature map.** Its sections are the groups of `feature-map.md` that have a built feature, in the same order (Connect, Understand, Evaluate, Recall), after Home; each tab is one feature of that group, named as the feature map names it and in its order. A feature is found where the feature map puts it, the UI needs no grouping of its own, and a new feature has an obvious place.

| Section (feature map group) | Question | Tabs |
| --- | --- | --- |
| **Home** `/` | Is the graph healthy, and what needs attention? | One page: health strip; a card for Connect, Understand, and Evaluate, listing each tab with what it is for and a short preview; the Recall search box with what Search is for |
| **Connect** `/connect/…` | Which relationships are not written yet? | Suggested links (unlinked pairs of similar notes), Logical inference (the rule candidates) |
| **Understand** `/understand/…` | What is the shape of my knowledge? | Topic clusters, Hub notes, Hierarchy, Relationship explanation (the paths between two notes) |
| **Evaluate** `/evaluate/…` | Where is my knowledge strong or weak? | Reading gap, Most-wanted, Orphans, Open questions |
| **Recall** `/recall/…` | What do my notes say about this? | Search (by meaning or by words) |

The feature map's MCP tools are not a page; they are the MCP server (`mcp.md`).

**Graph health** (`/health`) sits in the top bar between Home and Connect, as one page with no tabs; the status dot and the Home health strip link to it too. It is not a feature map group: it checks the graph every feature reads. The vector index's chunk count is listed under Totals, beside notes and edges.

Rules:
- **A section route without a tab** redirects to its first tab. A section with one tab shows no tab bar.
- **Each tab has a short description**: what it is for, in one sentence from the feature's question in the feature map, with no detail its page already gives and no relation names where the set can grow. Home lists it under the tab's name, and the tab bar shows it as the tooltip. It is set once, with the tab, in `web/src/sections.ts`. Tabs show no counts: a tab's page shows how many rows it has.
- **One tab per feature, as the feature map lists it.** Two features share a tab only when one is a view of the other. A group of the feature map becomes a section with its first built feature; nothing else is a new section.
- **A tab that waits for `embed`** (Suggested links) is always shown, with a "run `vaultgraph embed`" message until the vector index exists.
- **Old routes redirect:** the routes from before the sections followed the feature map (`/gaps/…`, `/structure/…`, `/connections/…`, `/search`) go to their new place with their query, so bookmarks keep working (`MOVED` in `sections.ts`).
- **The note page's breadcrumb** names the section and tab the note was opened from ("Evaluate › Orphans"), so the way back is one click.

### List pages
Outside the top bar, reached by links:

- **Note** (`/note?path=`), from every note name, the go-to-note box, and search results. See [The note page](#the-note-page-as-the-hub).
- **Notes** (`/notes?…`), from the Graph health metrics: the note total, empty notes, the vector index, each type and subtype. It lists every note with its type, subtype, words, notes linked in and out, typed edges, unresolved links, chunks, and modified date. Its filters (type, subtype, tag, and yes/no for empty, linked, typed relations, unresolved links, embedded) are defined once in `web/src/noteFilters.ts`, so any page can link to a slice with `notesUrl()`; a new filter is one entry there. `linked=no` is the same set as Evaluate › Orphans.
- **Edges** (`/edges?…`), from Graph health's edge total and each edge type, a note page's "All N out" and "All N in", and the Notes page's In and Out numbers. It lists every note-to-note edge: from, relation, to, where it is written, and the evidence line; filters for relation, kind (plain link, typed relation, frontmatter), the type and subtype of each end, where it is written, "also typed" (a plain link beside a typed edge), and one note at either or one end, shown as a removable chip (`edgeFilters.ts`).

Both list pages share `listFilters.ts` and `FilterBar`, so a third list page is a set of `FilterDef`s and its columns.

## Visual design
- **Dense and calm.** This is a working tool over ~1200 notes: tables, small type, little decoration, no shadows or card grids. One accent, a deep moss (`#2E6A58` light, `#7FC1AA` dark), on a pale lichen-grey page; label colors (Evergreen green, Literature ink blue, Reference ochre, Artifact plum) are the only other colors, and the same everywhere: dots beside note names, badges, graph nodes.
- **One bold element:** each section's question, set large on Home, with its tabs and their descriptions under it in quiet text. Everything else stays quiet.
- **Light and dark** through CSS variables and `prefers-color-scheme`.
- **Text in both languages.** Note names are Vietnamese and English. The one typeface is Be Vietnam Pro (bundled through `@fontsource`, no network at run time), drawn for Vietnamese diacritics, with tabular numbers. Every search box (go-to-note, table filters, the Hierarchy search, Words search) matches each word of the query, in any order, with or without accents (`plain()` in `text.py` and `names.ts`: "tham ai" finds "Tham ái", "duong" finds "Đường"); Words mode highlights the matches the same way.
- **Long lists page** at 50 rows, the page in the URL, back to the first on a new filter or sort.
- **A vector search that finds the model unloaded** (the first, or the first after a quiet spell) loads it for a few seconds; a loading message shows after one second.

## The note page as the hub
Most features say something about a single note, so the note page grows a panel per feature instead of each feature getting its own detail page.

| Panel | Shows |
| --- | --- |
| Header | Title, label, subtype, path, words, chunks, mtime, open in Obsidian; for a note with blocks (Literature), "Review N blocks", opening them on Reading gap |
| Properties | The topic and subtopic the note is in ("Data Architecture › Data Engineering"), linking to the topic's page, left out when it is in none; aliases, tags, entity properties (only those the note has: nulls and empty lists, such as an event's `years` on a person, are left out) |
| Relations | The compass, a cross with the note in the middle (title, type and subtype badges) and each related note on a side by what its relation means (`relations.compass` in `config.yaml`): Broader above, Narrower below (the narrower ideas and what follows), Related to the left, Contrasts to the right. Each side's header has its arrow, name, a count of its notes, and its N/S/W/E key. A relation written in the other note shows under its inverse name, on the opposite side for above and below ("Members", "Examples"); on the left and right, where position doesn't tell, an arrow does ("Supports →", "← Supported by"). Related notes are chips, title and subtype, that open the note and so recentre the compass; an empty side shows only its header, with a dashed border; a crowded side scrolls inside. A narrow panel stacks the sides: Broader, the note, Related, Contrasts, Narrower. Under it: plain links with no relation yet (links to, linked from), other links (frontmatter edges), and links to notes not written yet with how many notes want each. The header links to the note's edges on the Edges page |
| Hierarchy | The note in its trees, 2 levels up and 2 down, drawn as on the Hierarchy focus page: the tree cards in a row (a click shows another tree in the panel, the URL unchanged), then the outline: "N more above" when the path has more ancestors, the ancestors muted, the note highlighted with "N notes below", "+N siblings", and "▸ N below, beyond depth 2" opening a branch in place; the ▾ before a note with children collapses its subtree, as on the focus page. Names open their note pages; "Open in Hierarchy" and "N more above" open the focus page with the tree shown. A note in no tree says "Not in any hierarchy yet"; a note in a cycle shows the cycle |
| Similar notes | Nearest notes by chunk vectors, unlinked ones marked; links to the note's missing links. Directly above Neighbourhood |
| Neighbourhood | `GraphView`, 1 or 2 hops, with a key of the type tags for its node colours |

Each panel is its own component and its own request, so a slow or unavailable one (no vector index yet) doesn't hold up the rest.

## Pages
What each built page shows, by the work that added it. The endpoints behind each row are in `backend.md`, Endpoints.

| Built with | Pages |
| --- | --- |
| **First build** | Home; Connect › Logical inference; Understand › Hub notes, Hierarchy; Evaluate › Reading gap, Most-wanted, Orphans, Open questions; Recall › Search; Note; Notes; Edges; Graph health |
| **Relationship explanation** | Understand › Relationship explanation (`/understand/relationship?a=&b=&hops=`): two note boxes with a swap button, a length select, one row per path read left to right (typed steps in the accent, an arrow for each edge's direction) opening to each step's evidence; "They are N steps apart" with a button to show them; "No chain of links joins them", naming an end with no links, with a link to compare their text in the Suggested links pair window. Linked from a "How is this related to…" box in the note page's Neighbourhood header, the pair window ("How are they connected?"), and the Understand card on Home |
| **Hierarchy redesign** | Understand › Hierarchy is the tree index (`/understand/hierarchy`): "N trees of … relations", a cycles line ("0 cycles · every tree has a clear root", or a warning listing each cycle's notes), the Hierarchy search, then a feature table with one row per tree (root, "Notes below": every note under the root at any depth, depth, last change, "Focus →"), largest first, sorted by a click on a column header, 50 a page; no tree is expanded. Picking a note or a tree opens the focus page (`/understand/hierarchy/focus?note=&root=&up=&down=`, the Hierarchy tab still current; without a note it goes to the index): the search (the Hierarchy tab leads back to the index); a breadcrumb with ← back; the title, linking to the note page; Up (1, All) and Down (1, 2, All); Open in Obsidian. The outline has a level column (L0…), the ancestors muted, the note highlighted with "N notes below", "+N siblings" opening them after that row's subtree (after the notes below the focused note, the nearest level first), the notes below to the chosen depth with "▸ N below, beyond depth D" opening that branch alone; the ▾ before the focused note and before each note below with children shown collapses its subtree (▸ and "N below" then, a click opens it again), kept on the page only; every relation as a `RelationTag`; any name refocuses, keeping the tree. A side panel lists the trees the note is in as cards ("In N trees"), one per path from a root: the root, "via" the notes between, the level and the tree's size; with several, the card shown is marked and a click shows another tree (the URL keeps only the root, so with two paths to one root a reload shows the first). Under them, the parent in this tree and the relation counts below. A note in no tree says "Not in any hierarchy yet" with a link to its note page; a note in a cycle shows the cycle |
| **Missing links** | Similar notes panel (linked or not; "duplicate?" at the same `duplicate_score` as the list); Connect › Suggested links tab (route `/connect/missing-links`; filters in `missingLinkFilters.ts`, with a box to type a note into, matching either end of a pair), read-only, with a Details window per pair (a "Copy link" button beside each note's name) (open pair in the URL as `detail_a`/`detail_b`; the Similar notes panel opens it too with Compare); the evaluation in a window opened from Suggested links ("Evaluate the suggestions", `?evaluate=1`), fetched only when opened |
| **Topic clusters** | Understand › Topic clusters (`/understand/topic-clusters`): where every note is (in a topic, in a small group, without links, the last linking to Orphans), each count with its share of all notes, then one row per topic with the type of the note it is named after, its notes and their share of all notes ("125 (10%)"), its notes by type and its links inside and outside; the filter box matches any note in a topic. `?topic=<path>` opens the page of the topic holding that note: its notes, for a split topic grouped by subtopic, then "In no subtopic". A subtopic's row shows the type and subtype of the note it is named after and the number of links inside it, with its notes indented below. The groups start collapsed; a click on a header expands one, "Expand all" and "Collapse all" every one, and sorting and filtering work inside them. The address is a note, so the link still works after a sync changes the topics; a note with no topic says so above the list |
| **Blocks** | Evaluate › Reading gap: Blocks and Linked columns; filters (`readingGapFilters.ts`) for Progress (not started, no blocks, no block linked, some blocks linked, every block linked), Subtype, and Status; a row's Blocks count opens the note's blocks in a wide window (`?review=<path>`, the state shown as `&state=`; the note page's "Review N blocks" links there). Each block is a row: its text on the left as basic Markdown, four lines and "Show all", on the right its state and the notes that hold it, a link and a score each, with a "Passage" button per note for the heading and excerpt behind its score; counts per state filter the rows; headings group them. "Evaluate the block matching" (`?evaluate=1`) is a window fetched only when opened. The section count is every row on the list, as the page shows it unfiltered |

## Checking by hand
After each sync change, compare the Home and Graph health counts with the sync report (`output/sync-run.md`) and a Cypher count in Neo4j.

## Open questions
- **Book chapters in graph views:** collapse a book's chapters into one node, or leave the node limit to bound them.
- **Note text in the app:** whether the note page shows the cleaned kept sections (from the chunks), so a note can be read without switching to Obsidian.
