# Project plan: GraphRAG over the Obsidian vault

Goal: build the data foundation and the non-LLM features first, so the later agents for the use cases in `00-feature-map.md` sit on a tested graph, a vector index, and an evaluation baseline.

Source specs: `00-feature-map.md`, `00-vault-information.md`.

## Phase 0: Setup (½ day)
- **Stack:** Python with `uv`, `python-frontmatter`, the official `neo4j` driver, and Qwen3-Embedding-4B for embeddings, run locally through `sentence-transformers`.
- **Neo4j holds both the graph and the vectors.** Run Neo4j 5 Community in Docker (`docker-compose.yml`) with the APOC and Graph Data Science (GDS) plugins. The native vector index stores the embeddings, Cypher handles traversal and path queries, and GDS provides PageRank, betweenness, and Leiden.
- **Credentials** go in `.env`, which stays out of git.
- **Config file:** vault path, the folders to include (`Evergreen/`, `Literature/`, `Reference/`, `Artifact/`) and the exclusions (`*.excalidraw.md`, `Reference/Template - Reference Note.md`).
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
- Extract `(has_chapter:: [[X]])` fields from book parent notes, in the order they appear. They become `:HAS_CHAPTER` edges, separate from the typed relation vocabulary.
- **Tests:** build a fixtures folder of 15–20 real notes covering each edge case: Vietnamese titles, empty notes, links to notes that don't exist yet, stray text before `Created:`, empty template sections, book parents and chapters.
- **Output:** `notes.jsonl`.

## Phase 2: Graph build in Neo4j
Full schema: `02-graph-design.md`.

- **Schema:**
  - Nodes: `:Note` with a second label for the type (`:Evergreen`, `:Literature`, `:Reference`, `:Artifact`) and a `subtype` property. Links to notes that don't exist yet are not nodes. Their targets are kept in the source note's `unresolved_targets` list.
  - Edges: `:LINKS_TO` for every wikilink and embed, and frontmatter edges such as `:AUTHORED_BY` and `:INVOLVES`. Each typed relation gets its own relationship type (`:BELONG_TO`, `:INSTANCE_OF`, `:LEAD_TO`, …) with `source: "user"`. Machine-made candidates are stored as separate `:Suggestion` nodes and only become edges after they are accepted and written into the vault.
- **Constraints:** a unique `path` on `:Note`, and an index on `title_key`.
- **Loader:** an idempotent script that reads `notes.jsonl` and `MERGE`s every node and edge, so a re-run updates the graph without duplicating anything.
- **Link resolution:** the target is the text before any `|`, `#`, or `^`. Match it against note titles (or the path, for `[[folder/Note]]` links), NFC-normalized and case-insensitive, against a list of every file in the vault. Frontmatter aliases are not used, because Obsidian doesn't resolve links by alias either. Links to excluded folders and non-note files are dropped and counted.
- **Stats report:** Cypher queries for node counts by type, edge counts by relation, unresolved targets, dropped links. Read through it and fix the parser until the numbers look right.

## Phase 3: Graph-only features (no LLM)
These are cheap to build, and they show quickly whether the graph is correct. Keep each one as a named `.cypher` file so the MCP tools can reuse them later.
- **Plain Cypher:** orphan notes, most-wanted notes (`unresolved_targets` ranked by how many notes link to them), read vs. written gap, open questions
- **GDS:** hub notes (PageRank, degree)
- **Hierarchy view:** variable-length paths over `:BELONG_TO|INSTANCE_OF`, including cycle and conflicting-parent detection
- **Logical inference rules** (transitivity, symmetry, chains): Cypher queries that return candidate edges. They write nothing to the graph.
- **Output:** one markdown report, which becomes an early version of the weekly knowledge report.

## Phase 4: Embeddings and missing links
- Split notes into chunks by section, then embed each chunk with Qwen3-Embedding-4B.
  - Use the full 2560 dimensions. The model can output fewer (32–2560), but the vault yields only a few thousand chunks, so storage isn't a concern. Neo4j's vector index takes up to 4096 dimensions.
  - The dimension is fixed when the vector index is created. Changing it later means re-embedding every chunk and rebuilding the index.
  - The model expects a task instruction on queries only, e.g. `Instruct: Given a question, retrieve notes that answer it\nQuery: <text>`. Embed note chunks without an instruction. Keep the instruction strings in config so Phases 4 and 6 use the same ones.
  - It handles Vietnamese and English, and its 32k-token context covers even long notes.
- Store each chunk as a `:Chunk` node with an `embedding` property, linked by `(:Chunk)-[:PART_OF]->(:Note)`. Create a cosine vector index on `:Chunk(embedding)` with 2560 dimensions.
- **Missing link suggestions:** a vector index query finds similar chunks, then a Cypher filter keeps only note pairs with no existing edge between them.
- **Evaluation:** hide about 20% of the existing typed relations and measure how many of them the suggestions recover (recall@k). This becomes the baseline for every later relation feature.

## Phase 5: Clusters
- Project the note graph into GDS, run Leiden, and write the result back as a `community` property on each `:Note`.
- Build the topic map by aggregating edges between communities in Cypher.
- Find bridge notes by combining GDS betweenness with a participation coefficient computed in Python (GDS has no built-in for it). Exclude MOCs and book parent notes.
- Have an LLM name and summarize each cluster. This is the first LLM call in the project, and it's small and easy to check.

## Phase 6: Simple Local Q&A as a fixed pipeline
- Vector index hit → Cypher expansion to 1–2 hop neighbors → rerank → answer with wikilink citations, run from a CLI.
- Write 20–30 golden questions that the notes can answer, half in Vietnamese and half in English, and use them for regression testing.

## Phase 7: Agents
With the pieces above tested, add the LLM-heavy features one at a time, each with its own evaluation:
1. Typed relation inference, using the existing relations as few-shot examples and the Phase 4 split for scoring
2. The suggestion review queue, which writes `(relation:: [[X]])` to the vault only when a suggestion is accepted
3. Contradiction finder, cross-domain analogies, global Q&A
4. MCP tools (`search`, `explain_path`, `suggest_links`, `cluster_report`)

## Open decisions
- [ ] **Vault path**
- [ ] **LLM:** local (Ollama, e.g. Qwen) or an API. It must handle Vietnamese.
- [x] **Embedding runtime:** `sentence-transformers` for Qwen3-Embedding-4B. Keep it, since switching runtimes can produce slightly different vectors and would mean re-embedding everything.
- [ ] **Neo4j hosting:** local Docker (assumed above), Neo4j Desktop, or AuraDB. AuraDB Free does not include GDS.
