# MCP server

The MCP server gives an agent in a chat application (Claude Code, Claude Desktop, Kiro, any MCP client) what the graph and the chunk vectors know: how a note relates to the notes around it, where it sits in the trees, how two notes connect, the topics the links form, graph health, and search by meaning. It only reads. What it shares with the API (the `Runtime`, the read-only client, the embedder's lifetime, the Host check) is in `backend.md`; the feature functions it wraps are in `architecture.md`; how to connect a chat application is in `README.md`.

## Running it

`src/vaultgraph/mcp/server.py`, built with the official Python MCP SDK (`mcp`).

| Command | Transport | For |
| --- | --- | --- |
| `make serve-mcp` (`vaultgraph mcp --http`) | Streamable HTTP at `http://127.0.0.1:<mcp.port>/mcp` (default `8766`) | Every chat session at once: one process, so the embedding model and the caches are shared |
| `vaultgraph mcp` | stdio | A chat application that starts the server itself (`uv run --project <repo> --extra embed vaultgraph mcp`, with `cwd` set to the repo) |
| `make inspect-mcp` | HTTP, to the server `make serve-mcp` runs | The MCP Inspector in a browser: list the tools, call them by hand, read their results |

- **Neo4j must be running** (`make up`). A Neo4j that is down doesn't stop the start; each tool then returns an error that says to start it.
- **Results follow the latest `sync` and `embed`** without a restart. Restart the server after changing its code.
- **Stopping:** Ctrl-C or `kill` stops the HTTP server within 3 seconds (`SHUTDOWN_SECONDS`), even with sessions still connected.
- **Logs** go to stderr in both transports; over stdio, stdout carries the protocol.

## Rules

1. **Beside an Obsidian MCP server, not in place of one.** Reading a note, its frontmatter, listing notes, and search by words are the Obsidian server's job (e.g. `mcp-obsidian`); this server has no tool for them. Its results give each note's vault path, which the agent passes to the Obsidian server.
2. **No feature logic in tools.** A tool resolves its note arguments, calls one feature function, and cuts the result to what a chat model reads: each note once, no passage it doesn't need. Where the feature function's record already fits, it is returned as is, the same the API returns (`Compass`, `HierarchyFocus`, `Hubs`, `OrphanRow`, `TopicTable`, `NoteTopicInfo`); otherwise the server builds a record of its own from it (`Page`, `BridgePage`, `Overview`, `Explanation`, `SearchResults`, `Blocks`).
3. **Read-only, always.** It writes neither to Neo4j nor to the vault, and can't start a `sync` or an `embed`.
4. **Local only.** It listens on `127.0.0.1`, accepts only the Host `127.0.0.1:<port>` or `localhost:<port>` (against DNS rebinding), and refuses any browser `Origin`: chat applications send none. It has no authentication, so any program on this machine can read through it.

## Conventions

- **Notes** are named by their vault path (`Folder/Title.md`) or their title, any case, accents optional (`resolve_note`). A title in two folders is an error that lists both paths; no match lists the closest titles.
- **Results** are sent twice in one reply, as MCP allows: as structured content, and as the same JSON in the text content, compact (no indentation; Vietnamese as is). The SDK's default indents the text, which made it about a third longer.
- **Lists** (`orphans`, `bridge_notes`) take `limit` (default `mcp.default_limit`, at most `mcp.max_limit`) and `offset`, and return a `Page`: `items`, `total`, `offset`, and `has_more`.
- **Passages** from the chunk index (`semantic_search`, `extraction_coverage`) are cut at a word to about `mcp.excerpt_chars`, ending in "…", and say they were cut, so the agent reads the whole note through the Obsidian server before quoting it.
- **Errors** are tool errors that say what to do: start Neo4j (`make up`), with GDS for the topics, run `vaultgraph embed`, start the server with `--extra embed`, or which notes a title could mean. Any other failure is a bug and is raised as it is.
- **Instructions:** the server sends chat applications a short guide (`INSTRUCTIONS`): what the server is for, the vault's languages and note types, how typed relations are written, which tool answers which question, and the conventions. Keep it in step with the tools.

## Sessions (HTTP only)

- At most `mcp.max_sessions` (10) sessions are open. A client that connects when that many are open is refused with a `503`, and the server logs `Refusing to open a new session`, until one ends: raise the setting or close chat applications.
- A session with nothing in flight and no open stream for `mcp.session_idle_minutes` (10) is closed; its client's next call gets a `404` and opens a new session.
- A session that keeps a stream open never counts as idle, and the server can't end a client's process: a chat application that keeps one process per chat (Claudian in Obsidian, for one) holds its sessions until it quits.

## Tools

Eleven tools, each answering one kind of question about the graph or about meaning. Lists of work (notes to write, links to add, Literature notes to process, open questions, inferred relations) are not here: they are the web app's, where the person does that work.

### What the model reads

A chat model chooses a tool from three texts, and nothing else: the server's **instructions** (sent once when a session opens), each tool's **name and description**, and each parameter's **description**. All three live in `src/vaultgraph/mcp/server.py`:

| Text | Where in the code |
| --- | --- |
| Instructions | `INSTRUCTIONS` |
| A tool's description | the docstring of the tool's function in `build_server` |
| A parameter's description | `Field(description=...)` on the parameter; `NoteArg`, `Limit`, and `Offset` are shared by several tools |

The texts below are copied from the code: the code is what the model reads, so change it there first, then here. A client reads the tool list when it connects, so restart the server and reconnect the chat application to see a change; `make inspect-mcp` (Tools, List Tools) shows the texts exactly as a client receives them.

#### Instructions

> vaultgraph: the graph of one Obsidian vault (a personal knowledge base), and search by meaning over its notes. Read-only.
>
> Use this server to understand how the notes connect: how a note relates to the notes around it, where it sits in the trees of broader and narrower ideas, how two notes connect, which topics the links form and which notes connect them, which notes are central or unconnected, and which notes discuss a subject. It doesn't return a note's full text: read a note through the Obsidian MCP server, by the `path` given here. Lists of work (notes to write, links to add, Literature notes to process) are in the vaultgraph web app, not here.
>
> ## The vault
> - Notes are in Vietnamese and English. Search in the language of the notes you want, or try both.
> - Each note has a type: Evergreen (the author's own ideas, with a subtype: concept, argument, question, procedure, method, theory, model), Literature (notes on books, articles, courses), Reference (people, organisations, places, events), or Artifact.
> - Notes connect by typed relations written as `(relation:: [[Note]])`, such as belong-to, instance-of, lead-to; by frontmatter fields that name a note; and by plain [[links]] with no type.
> - The links group the notes into topics, found from the links rather than folders or tags, and computed again after each sync. A topic is named by the title of its most linked Evergreen or Reference note, which is not a summary: don't describe a topic from its name.
>
> ## Pick a tool by the question
> - To start: `overview` gives the counts, the failing health checks, the last sync, and whether search by meaning is available.
> - One note: `note_compass` sorts its relations by meaning (broader, narrower, alike, contrasting) and lists its plain links; `note_tree` shows its place in the belong-to, instance-of, and contribute-to trees; `note_topic` its topic and the other topics it connects. To understand a note, call `note_compass` and `note_topic` together.
> - Two notes: `explain_path` shows how they connect through the graph.
> - Notes about a subject, or related to a note: `semantic_search` matches by meaning, across both languages; for a note, search for its title or main idea. For exact words, use the Obsidian server's search.
> - A Literature note: `extraction_coverage` shows which of its blocks an Evergreen note already covers.
> - The topics the links form: `topics` is a table of them to start from; `bridge_notes` lists the notes that connect them.
> - The shape of the graph: `hub_notes` lists the most central notes; `orphans` the notes with text that nothing connects.
> - `semantic_search`, `hub_notes`, `orphans`, and `bridge_notes` take `type` and `subtype` to keep one kind of note, such as only Evergreen concepts: ask for it rather than filtering a longer list.
>
> ## Conventions
> - A note argument takes the note's vault path (`Folder/Title.md`) or its title, in any case, with or without accents. If a title matches several notes, the error lists their paths: call again with one of them.
> - Cite a note as [[Title]], its file name without `.md`.
> - `orphans` and `bridge_notes` return `limit` rows from `offset`, with `total` and `has_more`. For more rows, call again with a higher `offset`.
> - Text from `semantic_search` and `extraction_coverage` is an excerpt: the start of a passage. Read the whole note through the Obsidian server before quoting or summarising it.
> - An error says what to do, such as start Neo4j or run `vaultgraph embed`. Tell the user; don't retry the same call.

#### Shared parameters

| Parameter | Type | Description the model reads | Bounds |
| --- | --- | --- | --- |
| `note`, `a`, `b` (`NoteArg`) | string, required | The note's vault path (Folder/Title.md) or its title, any case, accents optional | resolved by `resolve_note` |
| `limit` (`Limit`) | integer, optional | Rows to return; default and maximum in the server's settings | ≥ 1; default `mcp.default_limit` (20), at most `mcp.max_limit` (100) |
| `offset` (`Offset`) | integer | Rows to skip, to read the next page | ≥ 0; default 0 |
| `type` (`TypeArg`) | `Evergreen`, `Literature`, `Reference`, `Artifact`, optional | Only notes of this type; every type when left out | the entity labels (`NoteLabel`) |
| `subtype` (`SubtypeArg`) | string, optional | Only notes of this subtype, such as concept or book (`overview` lists them by type), any case; any subtype when left out | trimmed and lowercased; an unknown subtype returns no rows |

### Which tool for which question

Tools that could look alike to a model, and what sets each apart. When a model picks the wrong one, sharpen the descriptions on both sides of the line here.

| The agent wants | Tool | Not |
| --- | --- | --- |
| Where to begin; the size and health of the graph | `overview` | |
| How one note relates to the notes around it, by what the relations mean | `note_compass` | `note_tree` (only the trees, but deeper) |
| Where one note sits in the trees of belong-to, instance-of, contribute-to | `note_tree` | `note_compass` (one hop) |
| How two notes are connected through the graph | `explain_path` | |
| Which topics there are, to start exploring | `topics` | `semantic_search` (notes about a subject) |
| Which topic a note is in, and which topics it connects | `note_topic` | `note_compass` (its relations to single notes); `bridge_notes` (the whole list) |
| Notes that connect topics | `bridge_notes` | `hub_notes` (central overall, not between topics) |
| Notes about a subject, in any words or either language | `semantic_search` | the Obsidian server's search (exact words) |
| Notes related to a note | `semantic_search` with its title or main idea | `note_compass` (only the notes it links) |
| Which blocks of a Literature note an Evergreen note covers | `extraction_coverage` | |
| The most central notes | `hub_notes` | |
| Only one kind of note (Evergreen, or Evergreen concepts) | `type`, `subtype` on `semantic_search`, `hub_notes`, `orphans`, `bridge_notes` | filtering a longer list |
| Notes with text that nothing connects | `orphans` | |
| A note's text or frontmatter, or the line a relation is written on | the Obsidian MCP server | every tool here |
| Notes to write, links to add, Literature notes to process | the web app | every tool here |

### The graph

#### `overview`

> Start here: how many notes of each type and subtype, edges by relation, when the graph was last synced, the health checks that fail (none when the graph is healthy), and whether the chunk index exists, which `semantic_search` and `extraction_coverage` need.

No parameters.

Returns `Overview`: `last_synced_at`, `notes`, `empty_notes`, `edges`, `unresolved_targets`, `by_label`, `by_subtype`, `edges_by_type` (`type`, `edges`), `failing_checks` (`title`, `failing`; empty when the graph is healthy), `duplicate_titles`, `chunk_index`, `chunks`. Calls `graph_health.report`.

#### `note_compass`

> A note's links, sorted by what they mean. `north`: broader ideas, and what it follows from. `south`: narrower ideas, and what it leads to, raises, or depends on. `west`: alike. `east`: contrasting. `label` is the relation as read from this note; `direction` is `out` when this note wrote it, `in` when the other did, `both` when it reads the same either way. An empty side has `hints`: keywords for what could go there. The sides hold typed relations only: `links_out` / `links_in` are the plain links to notes with no other relation, `other` the frontmatter edges, `unresolved` links to notes that don't exist.

| Parameter | Type | Default | Description the model reads |
| --- | --- | --- | --- |
| `note` | string | required | The note's vault path (Folder/Title.md) or its title, any case, accents optional |

Returns `Compass` (`backend.md`, Response models). Calls `compass.compass`.

#### `note_tree`

> Where a note sits in the trees of belong-to, instance-of, and contribute-to relations (child -> parent). A note can sit in several trees, and `paths` lists every one: each path from a root down to the note, one per tree (more when it has two parents in a tree), the largest tree first; each with the note's level, the tree's size and depth, the ancestors (root first) with their siblings, and the note's own parent relation and siblings. `below`: the notes under it, the same in every tree, `down` levels deep, `truncated` where more lie deeper. `size` counts every note below it; `relations_below` counts the edges below it by relation. `cycles`: cycles that hold the note. A note in no tree has no paths.

| Parameter | Type | Default | Description the model reads |
| --- | --- | --- | --- |
| `note` | string | required | The note's vault path (Folder/Title.md) or its title, any case, accents optional |
| `down` | integer, 1–10 | `2` | Levels below the note to list |

Returns `Trees`: the Hierarchy focus page's `HierarchyFocus` without `selected`. The page shows one tree at a time, so the API takes a `root` to pick it; a model reads every tree at once, so the tool has no `root`. Calls `hierarchy.hierarchy_focus`.

#### `explain_path`

> How two notes are connected: the shortest paths between them over every edge in either direction, at most a few, paths with more typed relations first. Each path is a list of steps `{from, relation, to, forward, evidence}`: `forward` is false when the edge is written in `to`, pointing at `from`; `evidence` is the line a typed relation is written on, or the sections a plain link is in. Also how many steps apart the notes are (`distance`, up to 12), how many shortest paths were left out, and a path of typed relations only (`typed_path`) when none of `paths` is one. No path: neither links to anything in reach.

| Parameter | Type | Default | Description the model reads |
| --- | --- | --- | --- |
| `a` | string | required | The note's vault path (Folder/Title.md) or its title, any case, accents optional |
| `b` | string | required | The note's vault path (Folder/Title.md) or its title, any case, accents optional |
| `hops` | integer, 1–12 | none | Longest path to show; default from the server's settings |

`hops` defaults to `paths.max_hops` (6). Returns `Explanation`: `a`, `b` (paths), `hops`, `distance`, `paths` (at most `mcp.max_paths`, each a list of `steps`), `more_paths`, `typed_path`, `a_linked`, `b_linked`. Each step is `{from, relation, to, forward, evidence}`, every note once as its vault path; where two edges join a step's notes, the typed one is shown. Calls `relationship.explain_path`; the web app's Relationship explanation page shows the full result.

#### `hub_notes`

> The most central notes by PageRank over the links, with their in-links and how many notes reach them within 2 and 3 links. With `type` or `subtype`, the most central notes of that kind, still ranked against every note in the vault: `rank` is the vault-wide rank, not the position in this list, so a filtered list can start at rank 45 and skip numbers. Read a high rank as "this kind of note is not central in the vault". `error` says why when it can't run.

| Parameter | Type | Default | Description the model reads |
| --- | --- | --- | --- |
| `type` | `Evergreen`, `Literature`, `Reference`, `Artifact` | none | Only notes of this type; every type when left out |
| `subtype` | string | none | Only notes of this subtype, such as concept or book (`overview` lists them by type), any case; any subtype when left out |
| `limit` | integer, ≥ 1 | none | Rows to return; default and maximum in the server's settings |

No `offset`. Returns `Hubs`; `error` is set when Neo4j has no GDS. PageRank runs over the whole vault whatever the filter, and `rank` stays the vault-wide rank, so a filtered page can start at rank 45 (Literature on the real vault). Calls `hubs.hub_notes`.

#### `orphans`

> Notes with text that nothing connects: no edge in either direction. Empty notes (no text yet) are left out unless `include_empty` is true; `type` and `subtype` keep one kind of note, and `total` counts only those.

| Parameter | Type | Default | Description the model reads |
| --- | --- | --- | --- |
| `include_empty` | boolean | `false` | Also list notes with no text yet |
| `type` | `Evergreen`, `Literature`, `Reference`, `Artifact` | none | Only notes of this type; every type when left out |
| `subtype` | string | none | Only notes of this subtype, such as concept or book (`overview` lists them by type), any case; any subtype when left out |
| `limit` | integer, ≥ 1 | none | Rows to return; default and maximum in the server's settings |
| `offset` | integer, ≥ 0 | `0` | Rows to skip, to read the next page |

Returns `Page[OrphanRow]`; the filters apply before paging, so `total` counts the matching orphans. Calls `orphans.orphans`.

### Topics

These need GDS in Neo4j; without it each is a tool error that says so, not a result with `error` set, which a model can pass over. The topics, their map, and the bridge notes are cached by graph stamp: the first call after a `sync` computes them (about 1.5 s), later ones read the cache.

A topic is addressed by any note in it, as in the web app. Its `key` is the path of its most linked note, and its `label` the title of its most linked Evergreen or Reference note, so the two can come from different notes. Topics are computed again after a sync, so a key is good for one conversation.

There is no single tool with everything the note page shows: it would repeat `note_compass` and `note_tree`, and fail whole without GDS. The instructions tell the agent to call `note_compass` and `note_topic` together instead.

#### `topics`

> The topics the links form: groups of notes that link to each other more than to the rest of the vault. A table to start exploring from, largest first; each row gives the topic's size, how many subtopics it has, its notes per type, its linked note pairs inside and to the outside, and how many other topics it links to. `label` is the title of its most linked Evergreen or Reference note, not a summary: don't describe a topic from it. `notes` counts the vault's notes: in a topic, in a group too small to be one, or with no links. For notes about a subject, use `semantic_search`; for the notes that connect topics, `bridge_notes`.

No parameters. Returns `TopicTable`: `notes` (`in_topics`, `in_small_groups`, `no_links`: together, every note), and `topics`, every topic with `key`, `label`, `size`, `subtopics` (a count), `by_label`, `links_inside`, `links_outside`, `linked_topics` (a count). Only the table's counts: a name stands for dozens of notes, and given names with a few sample notes a model would describe the vault from them. Calls `topic_map.topic_table`.

#### `note_topic`

> Where a note sits among the topics the links form, and which other topics it connects. Use it with `note_compass` to understand a note. `topic` is a row of `topics`, null when the note has no links or is in a group too small to be one. `subtopic` is the smaller group inside it, null when the topic isn't split (`topic.subtopics` is 0) or the note is in none. `links_inside` / `links_outside`: how many notes it is linked with in its topic and outside it. `bridge`, null when it links into no other topic, has `connects`, the other topics and the notes it links there, and its `rank`, `kind`, `paths`, and `spread`, which `bridge_notes` explains.

| Parameter | Type | Default | Description the model reads |
| --- | --- | --- | --- |
| `note` | string | required | The note's vault path (Folder/Title.md) or its title, any case, accents optional |

Returns `NoteTopicInfo`: `note`, `topic` (a row of `topics`), `subtopic` (`key`, `label`, `size`), `links_inside`, `links_outside`, `bridge` (`rank`, `kind`, `paths`, `spread`, `connects`: `topic` and the paths of the linked `notes`). A note in no topic is an answer, not an error: all but `note` are null. Calls `note_topic.note_topic`.

#### `bridge_notes`

> Notes linked to a note of another topic, those that most routes pass through first. `paths`: the share of shortest routes between other notes that pass through it. `spread`: how evenly its links are shared between topics, 0 when all are in one. `kind` says which of the two is high (at or above `cutoffs`): Key connector (both), Main exit (paths), Possible connection (spread), Local note (neither). `connects`: the other topics, and the notes it links there. `rank` is vault-wide, also when filtered. For one note, use `note_topic`; for the most central notes overall, `hub_notes`.

| Parameter | Type | Default | Description the model reads |
| --- | --- | --- | --- |
| `kind` | `Key connector`, `Main exit`, `Possible connection`, `Local note` | none | Only bridge notes of this kind |
| `topic` | string | none | Only bridge notes in this topic: its `key`, its name, or any note in it |
| `type` | `Evergreen`, `Literature`, `Reference`, `Artifact` | none | Only notes of this type; every type when left out |
| `subtype` | string | none | Only notes of this subtype, such as concept or book (`overview` lists them by type), any case; any subtype when left out |
| `limit` | integer, ≥ 1 | none | Rows to return; default and maximum in the server's settings |
| `offset` | integer, ≥ 0 | `0` | Rows to skip, to read the next page |

Returns `BridgePage`: a `Page` of `path`, `label`, `subtype`, `rank`, `topic`, `paths`, `spread`, `kind`, `connects`, with `cutoffs` and `ranked` (notes with a link). The filters apply before paging, so `total` counts the matching notes; ranks and cutoffs stay the whole vault's. A `topic` note in no topic is an error. Calls `bridge_notes.cached_bridge_notes`, `bridge_notes.filter_bridge_notes`.

### Search by meaning

These need the chunk index: before `vaultgraph embed` has built it they return "No chunk index yet: run `vaultgraph embed`." `semantic_search` also needs the embedding model (the `embed` extra); the first search loads it.

#### `semantic_search`

> Search the vault by meaning: the best passage of each of the notes closest to the query, with its heading and an excerpt. Finds notes that say the same thing in other words or in the other language; for the notes related to a note, search for its title or main idea. An excerpt is only the start of the passage (`cut` says when it goes on), so read the notes you use through the Obsidian MCP server by their `path` before quoting or summarising them. `type` and `subtype` search only that kind of note, and still return `limit` of them when there are enough. The first search loads the model (about 5 s). For exact words, use the Obsidian server's search.

| Parameter | Type | Default | Description the model reads |
| --- | --- | --- | --- |
| `query` | string, not empty | required | What to look for, in Vietnamese or English |
| `type` | `Evergreen`, `Literature`, `Reference`, `Artifact` | none | Only notes of this type; every type when left out |
| `subtype` | string | none | Only notes of this subtype, such as concept or book (`overview` lists them by type), any case; any subtype when left out |
| `limit` | integer, ≥ 1 | none | Notes to return; default 10 |

`limit` defaults to 10, at most `mcp.max_limit`. Returns `SearchResults`: `query`, `hits` (`path`, `title`, `heading_path`, `excerpt`, `cut`, `score`). With `type` or `subtype`, every chunk of the matching notes is scored exactly instead of asking the index, so the page is full whenever enough notes match; without, the index's candidates are scored again exactly, so a note scores the same either way. Calls `Runtime.search_chunks` (`search.search_chunks`).

#### `extraction_coverage`

> Each block of a Literature note (a top-level bullet with its sub-bullets, or a paragraph, from its Content), with the Evergreen notes it links and those closest to it in meaning (`matches`: path, score, `linked`). A score is the cosine similarity between the block and the note's closest passage. The result gives the two thresholds it was judged by: `min_score`, at or above which an unlinked note makes the block `similar`, and `min_match_score`, below which an unlinked note is left out of `matches` (linked ones are always listed). So a match scoring between the two is related to the block but doesn't cover it. A block's `state`: `linked` (it links an Evergreen note), `similar` (an unlinked one scores `min_score` or more), `new` (nothing that close: a candidate for a new Evergreen note, though it may list matches below `min_score`), or `short` (too few words to match; no matches listed). `counts` gives the blocks per state; `state="new"` returns only the blocks no Evergreen note covers yet. Use it to decide, block by block, whether to add a link, extend an Evergreen note, or write a new one. Block texts are excerpts: read the notes through the Obsidian MCP server before writing anything.

| Parameter | Type | Default | Description the model reads |
| --- | --- | --- | --- |
| `note` | string | required | The note's vault path (Folder/Title.md) or its title, any case, accents optional |
| `state` | `linked`, `short`, `similar`, `new` | none | Only the blocks in this state; every block when left out |

Returns `Blocks`: `note`, `applies`, `min_score` and `min_match_score` (from `blocks.min_score` and `blocks.min_match_score` in `config.yaml`, 0.85 and 0.80), `counts` (over every block), `blocks` (`block`, `heading_path`, `text` cut to `mcp.excerpt_chars`, `state`, `unresolved`, `matches` as `{path, label, score, linked}`), `excerpt_chars`. Calls `reading_gap.note_blocks`; the web app's note page shows the matches' passages.

### Writing a description

- **Lead with the job, in the agent's words:** what question the tool answers, before what it returns.
- **Draw the line to its neighbours.** Name the tool to use instead where two could be confused (`semantic_search` names the Obsidian server's search), and add the pair to the table above.
- **Name the fields the agent has to interpret** (`direction`, `cut`, `truncated`, `forward`, `state`), and what an empty result means.
- **Say what it can't do and where to go:** excerpts are not the note; the Obsidian server reads notes; the web app holds the lists of work.
- **Keep the instructions short and general:** what holds for every tool goes there, once; what holds for one tool goes in its description.
- **Check the change** in `make inspect-mcp`, then by asking a chat the questions in the table above and seeing which tool it calls.

### Adding a tool

A tool earns its place when a chat model needs it to answer a question no other tool answers; a list the person works through belongs in the web app. A new tool follows the steps in `architecture.md`, Adding a feature, end to end: a tool in `mcp/server.py` over the feature function, imported as `<name>_feature`, cut to what the model reads, and its entry here.

## Settings

The `mcp:` block of `config.yaml`:

| Setting | Default | Sets |
| --- | --- | --- |
| `port` | `8766` | The HTTP port (also `vaultgraph mcp --http --port`) |
| `default_limit` | `20` | Rows a list tool returns when the agent gives no `limit` |
| `max_limit` | `100` | The most rows one call may ask for |
| `excerpt_chars` | `400` | Where passages are cut |
| `max_paths` | `3` | Shortest paths `explain_path` shows (the web app shows `paths.max_paths`) |
| `max_sessions` | `10` | Open HTTP sessions |
| `session_idle_minutes` | `10` | When an idle HTTP session is closed |

The embedding model's unload after `embedding.unload_idle_minutes` is shared with the API (`backend.md`).

## Testing

| Layer | How |
| --- | --- |
| Unit (`tests/unit/test_mcp.py`) | Note resolution (path, title, alias, Vietnamese without accents, ambiguous, closest titles), paging, excerpt cutting, error messages, a path as steps (each note once, the typed edge shown, the typed-only path kept), compact JSON, the read-only client |
| Integration (`tests/integration/test_mcp.py`) | The tools called in-process through the SDK's client against the throwaway Neo4j: the tool list, results that match the API's (also filtered by `type` and `subtype`), every result's text equal to its structured content as compact JSON, search before and after `embed`, a new link seen without a restart, Neo4j down as a tool error, HTTP on `127.0.0.1` only |
| Integration (`tests/integration/test_mcp_topics.py`) | The three topic tools against the API's topics, topic map, linked notes, and bridge notes; a topic by its key, its name, or a note in it; a new link seen without a restart; no GDS as a tool error |
| Integration (`tests/integration/test_blocks.py`) | `extraction_coverage` against `note_blocks`: the same blocks and states, matches without passages, the `state` filter |
