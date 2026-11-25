# Architecture and code structure

The components, data flow, and repository layout for the project. It builds on `01-project-plan.md` (phases) and `02-graph-design.md` (Neo4j schema). Only Phases 0–3 are built first. Later components appear here so their place is known, but their folders are created when their phase starts.

## Principles
1. **The vault is read-only.** The only component allowed to write into the vault is `writeback`, which arrives with the suggestion review queue in Phase 7.
2. **Parsing is pure.** The parser turns file text into records with no Neo4j access and no file listing, so it can be tested on fixtures alone.
3. **Only `graph` talks to Neo4j.** Every other component goes through it. Cypher lives in `.cypher` files, not in Python strings, so the MCP tools can reuse the same queries.
4. **Models and LLMs sit behind interfaces.** The embedder and the LLM client are small Python `Protocol`s, so changing the embedding runtime later, or switching between a local and an API LLM, touches one module.
5. **Configuration over code.** The vault path, folders, exclusions, relation vocabulary, and instruction strings live in `config.yaml`. Secrets live in `.env`.
6. **Every run is idempotent.** Running `sync` twice in a row changes nothing the second time.

## Components

| Component | Responsibility | Reads | Writes | Phase |
| --- | --- | --- | --- | --- |
| `config` | Load `config.yaml` and `.env` into typed settings | files | | 0 |
| `vault.scanner` | List every file in the vault with an NFC-normalized path, and mark each as included note, excluded note, or non-note | vault | | 1 |
| `vault.parser` | Turn one note's text into a `ParsedNote`: the node (`EvergreenNote`, `LiteratureNote`, `ReferenceNote` or `ArtifactNote`, each a `NoteBase` with the shared `:Note` properties plus its entity's properties, including `role`), and beside it the cleaned sections, links, typed relations, `has_chapter`, and frontmatter edges | file text | | 1 |
| `sync.changes` | Compare scanned files with the `:Note` nodes in Neo4j by `path`, `mtime`, and `body_hash`, and mark each note `new`, `modified`, `unchanged`, or `removed` | scanner, `graph` | | 1 |
| `sync.resolver` | Build the title index from the file list, resolve link targets to note paths, collect `unresolved_targets`, and count dropped links | records, scanner | | 1 |
| `sync.pipeline` | Run scan → detect changes → parse → resolve → load, and write `output/notes.jsonl` and the full stats report `output/report.txt` as debug artifacts | all of the above | `output/` | 1–2 |
| `graph` | Neo4j driver, schema setup, loader (`MERGE` by `path`, delete removed notes, rebuild a note's outgoing edges), named query runner | `queries/`, `schema/` | Neo4j | 2 |
| `analytics` | GDS projections, PageRank, Leiden, betweenness, participation coefficient | `graph` | Neo4j properties | 3, 5 |
| `reports` | Stats report and knowledge report as markdown | `graph` | `output/` | 2–3 |
| `embed` | Chunker, embedder interface, chunk store | records, `graph` | `:Chunk` nodes | 4 |
| `suggestions` | Vector, rule, and LLM candidate generators, and the `:Suggestion` store | `graph`, `embed`, `llm` | `:Suggestion` nodes | 4, 7 |
| `llm` | LLM client interface and prompt templates | config | | 5 |
| `qa` | Local Q&A pipeline: vector hit → graph expansion → rerank → answer with citations | `graph`, `embed`, `llm` | | 6 |
| `writeback` | Write accepted suggestions into notes as `(relation:: [[X]])` | `:Suggestion` | vault | 7 |
| `mcp` | MCP server exposing `search`, `explain_path`, `suggest_links`, `cluster_report` | `graph`, `qa`, `suggestions` | | 7 |
| `cli` | Command-line entry point for every component | | | 0 onward |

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
    N --> A[analytics]
    A --> N
    N --> E[embed]
    E --> N
    N --> G[suggestions]
    G --> N
    N --> Q[qa / mcp]
    N --> RP[reports] --> O[output/*.md]
    G -.accepted.-> W[writeback] -.Phase 7.-> V
```

### One `sync` run
1. **Scan** the vault into a file list.
2. **Detect changes** by reading `path`, `mtime`, and `body_hash` of every `:Note` from Neo4j. A file whose `mtime` is unchanged is skipped without being read. A file whose `mtime` changed is parsed, and its `body_hash` decides whether it really changed.
3. **Build the rebuild set**: new and modified notes, plus notes whose links are affected by the change.
   - For a new note: notes whose `unresolved_targets` contain its `title_key`.
   - For a removed note: notes that had a `:LINKS_TO` into it.
4. **Parse** the rebuild set.
5. **Resolve** links against the title index built from the file list. The target is the text before any `|`, `#`, or `^`. Frontmatter aliases are not used, matching Obsidian. Links to excluded or non-note files are dropped and counted.
6. **Load** in one transaction per batch: delete removed notes, `MERGE` new and modified notes, then delete and recreate the outgoing `source: "user"` edges of every note in the rebuild set.
7. **Report** counts of new, modified, removed, and rebuilt notes, unresolved targets, dropped links, unknown inline keys, and duplicate titles.

Link resolution runs in the sync pipeline, so the parser stays pure and `notes.jsonl` already holds resolved targets.

## Code structure
The Python package and the CLI command are both named `vaultgraph`.

```
GraphRAG-obsidian-notes/
├── specs/                      # project documents
├── pyproject.toml              # P0: uv project, `vaultgraph` CLI entry point
├── docker-compose.yml          # P0: Neo4j 5 + APOC + GDS
├── config.yaml                 # P0: vault path, folders, exclusions, vocabulary
├── .env.example                # P0: Neo4j credentials
├── schema/
│   └── schema.cypher           # P2: constraints, indexes, vector index
├── queries/                    # P3: graph-only features, one per file
│   ├── orphans.cypher
│   ├── most_wanted.cypher
│   ├── read_vs_written.cypher
│   ├── open_questions.cypher
│   ├── hierarchy.cypher
│   └── rules/                  # P3: inference rules, return candidates only
├── src/vaultgraph/
│   ├── config.py               # P0: typed settings from config.yaml + .env
│   ├── cli.py                  # P0: `vaultgraph` commands
│   ├── models/                 # records, one module per graph
│   │   ├── domain.py           # P1: note nodes (NoteBase + one class per entity), ParsedNote, Link, TypedRelation, Chapter, FrontmatterLink, sync records
│   │   ├── lexical.py          # P1: Section; P4: Chunk
│   │   └── subject.py          # Entity, mentions, resolution (not scheduled yet)
│   ├── text.py                 # P1: NFC + case-fold keys, link target parsing
│   ├── vault/                  # P1: read the vault (no Neo4j)
│   │   ├── scanner.py          # list every file, mark included / excluded
│   │   └── parser/             # one note's text → ParsedNote
│   │       ├── frontmatter.py  # YAML, aliases, tags, author/people
│   │       ├── cleaner.py      # strip rules
│   │       ├── sections.py     # kept sections, heading_path, order
│   │       ├── links.py        # wikilinks and embeds
│   │       ├── fields.py       # typed relations, has_chapter
│   │       ├── entities.py     # per-entity properties (Evergreen, Literature, Reference, Artifact)
│   │       └── note.py         # assemble record, role, hashes
│   ├── sync/                   # P1–2: keep Neo4j in step with the vault
│   │   ├── changes.py          # new / modified / removed vs Neo4j
│   │   ├── resolver.py         # link target → note path
│   │   └── pipeline.py         # scan → changes → parse → resolve → load
│   ├── graph/                  # P2: the only code that talks to Neo4j
│   │   ├── client.py           # driver, sessions, batching
│   │   ├── schema.py           # apply schema.cypher
│   │   ├── loader.py           # MERGE notes, rebuild edges, delete removed
│   │   └── queries.py          # run queries/*.cypher by name
│   ├── reports/                # P2–3: stats and knowledge reports
│   ├── analytics/              # P3, P5: PageRank, Leiden, bridges
│   ├── embed/                  # P4: chunking + embeddings
│   ├── suggestions/            # P4, P7: candidate edges for review
│   ├── llm/                    # P5: LLM client, prompts
│   ├── qa/                     # P6: local Q&A with citations
│   ├── writeback/              # P7: accepted suggestions → vault
│   └── mcp/                    # P7: MCP tools
├── tests/
│   ├── fixtures/vault/         # P1: real sample notes
│   ├── expected/               # P1: expected ParsedNotes
│   ├── unit/                   # P1: parser, resolver (no Neo4j)
│   └── integration/            # P2: sync + queries on test Neo4j
└── output/                     # gitignored: notes.jsonl, reports
```

## CLI commands

| Command | Does | Phase |
| --- | --- | --- |
| `vaultgraph schema` | Apply constraints and indexes | 2 |
| `vaultgraph parse <file>` | Print the `ParsedNote` for one note, for debugging the parser | 1 |
| `vaultgraph sync [--full]` | Run the sync pipeline. `--full` ignores `mtime` and re-parses every note. | 1–2 |
| `vaultgraph stats` | Write the stats report | 2 |
| `vaultgraph report` | Run the Phase 3 queries and write the knowledge report | 3 |
| `vaultgraph embed` | Chunk and embed new or changed notes | 4 |
| `vaultgraph suggest` | Generate missing link and rule suggestions | 4 |
| `vaultgraph cluster` | Run Leiden, name topics, write the topic map | 5 |
| `vaultgraph ask "<question>"` | Local Q&A | 6 |

## Libraries

| Need | Library |
| --- | --- |
| Project and environment | `uv` |
| CLI | `typer` |
| Settings and records | `pydantic`, `pydantic-settings` |
| Frontmatter | `python-frontmatter` |
| Markdown structure (headings, code fences) | `markdown-it-py`, with regex for wikilinks and inline fields |
| Neo4j | `neo4j` (official driver), `graphdatascience` client for GDS |
| Embeddings | `sentence-transformers` (Qwen3-Embedding-4B) |
| Tests | `pytest`, plus a Neo4j container for integration tests |

## Testing
- **Unit tests** run the parser and resolver on `tests/fixtures/vault/` and compare with `tests/expected/`. They need no Neo4j and run in seconds.
- **Integration tests** start a throwaway Neo4j container, run `sync` on the fixture vault, and check node and edge counts and a few named queries. A second `sync` must report zero changes.
- **Real-vault check:** after each parser change, run `vaultgraph sync --full` on the real vault and read the stats report. Large shifts in counts point to a parsing bug.

