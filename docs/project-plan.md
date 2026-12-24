# Project plan: GraphRAG over the Obsidian vault

Goal: build the data foundation and the non-LLM features first, so the later agents for the use cases in `feature-map.md` sit on a tested graph, a vector index, and an evaluation baseline.

Sources: `feature-map.md`, `vault-information.md`.

## Phase 0: Setup (½ day)
- **Stack:** Python with `uv`, `python-frontmatter`, the official `neo4j` driver, and Qwen3-Embedding-0.6B for embeddings, run locally through `sentence-transformers` behind a backend interface, so a hosted service can replace it later.
- **Neo4j holds both the graph and the vectors.** Run Neo4j 5 Community in Docker (`docker-compose.yml`) with the APOC and Graph Data Science (GDS) plugins. The native vector index stores the embeddings, Cypher handles traversal and path queries, and GDS provides PageRank, betweenness, and Leiden.
- **Credentials and the vault path** go in `.env` (`VAULTGRAPH_VAULT_PATH`), which stays out of git. `--vault` overrides the path for one run.
- **Config file:** the folders to include (`Evergreen/`, `Literature/`, `Reference/`, `Artifact/`) and the exclusions (`*.excalidraw.md`).
- **Vault stays read-only.** All output goes to a separate `output/` folder until the review queue exists (Phase 7).

## Phase 1: Parser
Turn each note into a `Note` record with these fields: `path`, `title`, `aliases`, `type`/`subtype` (taken from the tag, falling back to the folder), `frontmatter`, `sections` (only the kept ones, already cleaned), `links`, `typed_relations`, `mtime`, and `body_hash`.

- **Change detection against Neo4j:** on each run, the parser lists the vault files and reads `path`, `mtime`, and `body_hash` of every `:Note` in Neo4j. Neo4j is the only record of what was loaded before, so there is no separate manifest file. A note is identified by its `path`.
  - **Existing:** the path is in both. If `body_hash` differs, the note is marked modified, otherwise unchanged.
  - **New:** the file has no `:Note` with that path.
  - **Removed:** a `:Note` whose path no longer exists in the vault.
  - Each record in `notes.jsonl` carries a `status` (`new`, `modified`, `unchanged`, `removed`) so the loader knows what to write or delete.
- Apply the strip rules: `# Activities` and `# Dashboard` sections, `datacorejsx`/`dataview` blocks, `= ...` inline queries, Templater blocks, tasks and inline task fields, block IDs.
- Extract every link form: `[[X]]`, `[[X|display text]]`, `[[X#H]]`, `[[X#^id|text]]`, embeds, and frontmatter links (`author`, `people`).
- Extract typed relations `(rel:: [[X]])`, with or without the space. A single line can hold several relations.
- Notes with chapters (books, courses) list their chapters as plain links in `# Content`: they become `:LINKS_TO` edges, with no chapter relation.
- **Tests:** build a fixtures folder of 15–20 real notes covering each edge case: Vietnamese titles, empty notes, links to notes that don't exist yet, stray text before `Created:`, empty template sections, notes with chapters and their chapters.
- **Output:** `notes.jsonl`.

## Phase 2: Graph build in Neo4j
Full schema: `graph-design.md`.

- **Schema:**
  - Nodes: `:Note` with a second label for the type (`:Evergreen`, `:Literature`, `:Reference`, `:Artifact`) and a `subtype` property. Links to notes that don't exist yet are not nodes. Their targets are kept in the source note's `unresolved_targets` list.
  - Edges: `:LINKS_TO` for every wikilink and embed, in the body or in frontmatter, and frontmatter edges such as `:AUTHORED_BY` and `:INVOLVES`. Each typed relation gets its own relationship type (`:BELONG_TO`, `:INSTANCE_OF`, `:LEAD_TO`, …) with `source: "user"`. Machine-made candidates are stored as separate `:Suggestion` nodes (from Phase 7) and only become edges after they are accepted and written into the vault.
- **Constraints:** a unique `path` on `:Note`, and an index on `title_key`.
- **Loader:** idempotent. It takes the parsed notes from the sync pipeline (`notes.jsonl` stays a debug artifact) and `MERGE`s every node and edge, so a re-run updates the graph without duplicating anything.
- **Link resolution:** the target is the text before any `|`, `#`, or `^`. Match it against note titles (or the path, for `[[folder/Note]]` links), NFC-normalized and case-insensitive, against a list of every file in the vault. Frontmatter aliases are not used, because Obsidian doesn't resolve links by alias either. Links to excluded folders and non-note files are dropped and counted.
- **Stats report:** Cypher queries for node counts by type, edge counts by relation, unresolved targets, dropped links. Read through it and fix the parser until the numbers look right.

## Phase 3: Graph-only features (no LLM)
These are cheap to build, and they show quickly whether the graph is correct. Keep each one as a named `.cypher` file so the MCP tools can reuse them later.
- **Plain Cypher:** orphan notes, most-wanted notes (`unresolved_targets` ranked by how many notes link to them), reading gap, open questions
- **GDS:** hub notes (PageRank, degree)
- **Hierarchy view:** paths over the relations in `relations.hierarchy` (`belong-to`, `instance-of`, `contribute-to`): a tree index, one note in focus with its paths to each root, and cycle detection
- **Logical inference rules** (transitivity, symmetry, chains): Cypher queries that return candidate edges. They write nothing to the graph.
- **Relationship explanation:** the shortest paths between two notes over every edge, typed relations first, each step with the line it is written on. An LLM sentence over the path comes with the LLM features.
- **Output:** one markdown report, which becomes an early version of the weekly knowledge report.

## Phase 4: Embeddings and missing links
- Split notes into chunks by section, then embed each chunk with Qwen3-Embedding-0.6B (`resources/embedding_models/qwen3-embedding-0.6b`). Built.
- Blocks: a Literature note's Content is chunked per block (a top-level bullet or a paragraph), and each block is shown beside the Evergreen notes it links or that are close by vector, on the note page and through MCP. Built.
  - Use the full 1024 dimensions. The model can output fewer (32–1024), but the vault yields only about a thousand chunks, so storage isn't a concern. If the evaluation shows the 0.6B model misses too much, the 4B model (2560 dimensions) is a config change plus `vaultgraph embed --rebuild`.
  - The dimension is fixed when the vector index is created. Changing it later means re-embedding every chunk and rebuilding the index.
  - The model expects a task instruction on queries only, e.g. `Instruct: Given a question, retrieve notes that answer it\nQuery: <text>`. Embed note chunks without an instruction. Keep the instruction strings in config so Phases 4 and 6 use the same ones.
  - It handles Vietnamese and English, and its 32k-token context covers even long notes.
- Store each chunk as a `:Chunk` node with an `embedding` property, linked by `(:Chunk)-[:PART_OF]->(:Note)`. Create a cosine vector index on `:Chunk(embedding)` with 1024 dimensions.
- **Missing link suggestions:** a vector index query finds similar chunks, then a Cypher filter keeps only note pairs with no existing edge between them. Built: computed by the API when read, from the stored chunk vectors (no model loaded, nothing written, no CLI command), and shown in the web app as Connect › Suggested links and the note page's Similar notes. Storing suggestions waits for the review queue (Phase 7).
- **Evaluation:** measure how many of the existing typed relations the suggestions recover (recall@k). Each typed relation is held out in turn (leave-one-out) rather than a random 20%: the vectors don't depend on edges, so this is cheap, deterministic, and uses every relation. It opens in a window from Connect › Suggested links and is the baseline for every later relation feature.

## Phase 5: Clusters
- Computed on read, as hub notes are: project the note graph into a temporary GDS graph, stream Leiden, and keep the communities in the API's and the MCP server's cache until a sync changes the graph. Nothing is written to Neo4j, and there is no CLI command for it.
- **Topic map:** aggregate the edges between communities. Built: computed by the API from the cached topics, and shown above the list on Understand › Topic clusters as a map and a matrix.
- **Bridge notes:** ranked by GDS betweenness, with a participation coefficient computed in Python (GDS has no built-in for it) beside it. Built: computed by the API, and shown on Understand › Bridge notes. Notes with chapters (Literature `book` and `course` notes) are included; the page filters by type and subtype.
- **MCP tools:** the topics and bridge notes are also served to chat applications: `topics`, `note_topic`, `bridge_notes`. Built.

## Phase 6: Simple Local Q&A as a fixed pipeline
- Vector index hit → Cypher expansion to 1–2 hop neighbors → rerank → answer with wikilink citations, asked from the web app (Recall › Local Q&A) or the MCP server's `ask` tool.
- Write 20–30 golden questions that the notes can answer, half in Vietnamese and half in English, and use them for regression testing.

## Phase 7: Agents
With the pieces above tested, add the LLM-heavy features one at a time, each with its own evaluation:
1. Cluster names and summaries: an LLM names and summarizes each Phase 5 cluster, cached with the clusters. The MCP tools `topics` and `note_topic` can then carry the summary. It's small and easy to check, so it comes first
2. Typed relation inference, using the existing relations as few-shot examples and the Phase 4 split for scoring
3. The suggestion review queue, which writes `(relation:: [[X]])` to the vault only when a suggestion is accepted
4. Contradiction finder, cross-domain analogies, global Q&A
5. MCP tools: built for Phases 1–5 (`vaultgraph mcp`: a note's relations and trees, `explain_path`, search by meaning, a Literature note's blocks, hubs and orphans, topics and bridge notes; see `mcp.md`); `ask` arrives with Phase 6

