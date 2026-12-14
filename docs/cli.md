# CLI

The `vaultgraph` command: ingestion only. It parses the vault, syncs it into Neo4j, and embeds the chunks; it also starts the two servers. Results are read in the web app (`ui-design.md`) or through the MCP server (`backend.md`), not in the CLI. The components it runs are in `architecture.md`; the setup and everyday use are in `README.md`.

## Commands

| Command | Does | Phase |
| --- | --- | --- |
| `vaultgraph config` | Print the effective settings, secrets masked | 0 |
| `vaultgraph parse <file>` | Print the `ParsedNote` for one note, for debugging the parser | 1 |
| `vaultgraph schema` | Apply constraints and indexes | 2 |
| `vaultgraph sync` | Run the sync pipeline and load Neo4j. `--full` ignores `mtime` and rebuilds every note; `--dry-run` writes only `output/`; `--offline` doesn't read Neo4j; `--allow-deletes` skips the delete guard. | 1–2 |
| `vaultgraph embed` | Chunk and embed new or changed notes, write `output/embed-run.md`. `--full` re-chunks every note; `--rebuild` drops the index and all chunks first; `--dry-run` writes nothing. | 4 |
| `vaultgraph pipeline` | The full flow: `sync`, then `embed`, in one run; notes sync parsed go to embed as they are. Writes `output/pipeline-run.md`. `--full`, `--allow-deletes` as for `sync`. If embed fails, the graph stays synced and the command says to run `vaultgraph embed`. | 4 |
| `vaultgraph serve` | Run the backend API on `127.0.0.1:<api.port>`; `--port`, `--reload`. The web app runs on its own port | UI |
| `vaultgraph mcp` | Run the MCP server: `--http` on 127.0.0.1 (`make serve-mcp`), or over stdio for a chat application to start | UI |

`sync` and `embed` stay separate commands; `pipeline` is the one that runs both. Neither the API nor the MCP server runs them, so a browser tab or a chat can't start a write.

## One `sync` run
```mermaid
flowchart TD
    V[(vault)] --> S["1. Scan: file list"]
    N[(Neo4j)] -->|"path, mtime, body_hash"| C
    S --> C["2. Detect changes:<br/>new, modified, unchanged, removed"]
    C --> RS["3. Rebuild set: changed notes<br/>+ notes whose links they affect"]
    RS --> P["4. Parse"]
    P --> R["5. Resolve links<br/>against the title index"]
    R -.-> J[output/notes.jsonl]
    R --> O{"--offline?"}
    O -->|yes| REP
    O -->|no| D{"--dry-run?"}
    D -->|yes| REP
    D -->|no| G{"Delete guard:<br/>too many removed?"}
    G -->|"yes, without --allow-deletes"| STOP["Stop: nothing written"] --> REP
    G -->|no| L["6. Apply schema, then load<br/>in one transaction"]
    L --> N
    L --> REP["7. Report: output/sync-run.md"]
```

1. **Scan** the vault into a file list.
2. **Detect changes** by reading `path`, `mtime`, and `body_hash` of every `:Note` from Neo4j. A file whose `mtime` is unchanged is skipped without being read. A file whose `mtime` changed is parsed, and its `body_hash` decides whether it really changed.
3. **Build the rebuild set**: new and modified notes, plus notes whose links are affected by the change.
   - For a new note: notes whose `unresolved_targets` contain its `title_key`.
   - For a removed note: notes that had any edge into it, including frontmatter edges.
4. **Parse** the rebuild set.
5. **Resolve** links against the title index built from the file list. The target is the text before any `|`, `#`, or `^`. Frontmatter aliases are not used, matching Obsidian. Links to excluded or non-note files are dropped and counted.
6. **Load** in one transaction for the whole sync: delete removed notes, `MERGE` the parsed notes, then delete and recreate all outgoing note-to-note edges of every note in the rebuild set. A sync that would delete many notes (more than 10, and more than 20% of the stored ones: a wrong or empty vault path) stops first, unless `--allow-deletes` is passed.
7. **Report** counts of new, modified, removed, and rebuilt notes, unresolved targets, dropped links, unknown inline keys, duplicate titles, what was written to Neo4j, and the time of each step, in `output/sync-run.md`.

Link resolution runs in the sync pipeline, so the parser stays pure and `notes.jsonl` already holds resolved targets.

## One `embed` run
`embed` chunks the notes Neo4j holds, so `sync` runs first. It reads their files with the same scanner and parser as `sync`.

```mermaid
flowchart TD
    N[(Neo4j)] --> ST["1. Read state<br/>and check the model"]
    ST -->|"another model or dimension<br/>(without --rebuild)"| ERR["Stop: run --rebuild"]
    ST --> PK["2. Pick notes:<br/>body_hash or chunking stamp changed"]
    V[(vault)] --> CH
    PK --> CH["3. Parse and chunk"]
    CH --> RU["4. Reuse stored vectors<br/>by text_hash"]
    N -->|stored vectors| RU
    RU --> D{"--dry-run?"}
    D -->|yes| REP
    D -->|no| PR["5. Prepare Neo4j:<br/>--rebuild drops chunks and index;<br/>schema, vector index online"]
    PR --> B["6. Next 50 notes"]
    B --> EM["Embed the chunks<br/>without a vector"]
    M[[embedding model]] --> EM
    EM --> W["Write in one transaction:<br/>replace chunks, set chunked_hash"]
    W --> N
    W --> MORE{"more notes?"}
    MORE -->|yes| B
    MORE -->|no| T["7. Tidy up: text_plain,<br/>orphan chunks, count"]
    T --> REP["8. Report: output/embed-run.md"]
```

1. **Read state:** `path`, `body_hash`, `chunked_hash`, and `chunked_with` of every `:Note`. Unless `--rebuild`, stop if the vector index or any stored chunk comes from another model or dimension, since their vectors can't share an index; the message says to run `--rebuild`.
2. **Pick the notes to chunk:** those whose `chunked_hash` differs from their `body_hash` (changed since the last embed), or whose `chunked_with` differs from the current chunking stamp (the chunking rules' version or the `chunking` settings changed). `--full` and `--rebuild` pick every note.
3. **Parse and chunk** each picked note: one chunk per kept section, a section over `chunking.max_chunk_tokens` split at the highest boundary that fits, and one chunk per block in the `chunking.split_by_block` sections. Each chunk's embedded text starts with `<title> > <heading_path>`. A chunk over the model's input limit stops the run as a chunker bug. A note in Neo4j but no longer in the vault is listed in the report, with "run `vaultgraph sync`".
4. **Reuse vectors:** a chunk whose `text_hash` matches a stored chunk of the same note keeps that vector, wherever it moved in the note. Only new or changed text goes to the model. `--dry-run` stops here: it reports what would be embedded, loads no model, and writes nothing.
5. **Prepare Neo4j:** `--rebuild` first drops the vector index and every chunk, and marks every note as not chunked. Then apply the schema and create the `chunk_embedding` index with `embedding.dimensions`, waiting until it is online, so a search right after the run sees it.
6. **Embed and write**, 50 notes at a time: embed the batch's chunks that need a vector (in batches of `embedding.batch_size`, on the device in `embedding.local.device`), then in one transaction delete the notes' old chunks, create the new ones with their vectors, `model`, and `embedded_at`, and set each note's `chunked_hash` and `chunked_with`. A batch that writes fewer rows than expected is rolled back. A failure leaves the batches already written in place, so the next run picks up from there.
7. **Tidy up:** fill `text_plain` (the accent-free text behind search by words) on chunks written before it existed, delete chunks whose note is gone, and count the chunks in Neo4j.
8. **Report** the notes picked and why, chunks reused, embedded, deleted, and created, token counts, the model, and the time of each step, in `output/embed-run.md`.

`chunked_hash` is the `body_hash` of the text that was chunked, so a note edited after the last sync is chunked again once the next sync stores its new `body_hash`.

## One `pipeline` run
```mermaid
flowchart TD
    SY["sync"] --> G{"delete guard stopped?"}
    G -->|yes| X["Stop: nothing written or embedded"]
    G -->|no| EM["embed, given the notes sync parsed"]
    EM --> OK{"embed failed?"}
    OK -->|no| REP
    OK -->|yes| KEEP["Graph stays synced:<br/>run vaultgraph embed"] --> REP
    SY -.-> R1[output/sync-run.md]
    EM -.-> R2[output/embed-run.md]
    REP["output/pipeline-run.md:<br/>each step's result and time"]
```

`sync`, then `embed`, in one process. The notes `sync` parsed go to `embed` as they are, so they aren't read and parsed twice; `embed` still picks its notes as above, so notes from an earlier sync that wasn't followed by an embed are caught up too. If the delete guard stops `sync`, nothing is written or embedded. If `embed` fails, the graph stays synced and the command says to run `vaultgraph embed`. Each step writes its own report, and `output/pipeline-run.md` sums them up.

## Run output
Every run writes its report to `output/` (gitignored), as Markdown with no list cut short:

| File | Written by | Holds |
| --- | --- | --- |
| `notes.jsonl` | `sync` | One line per note: `status`, `rebuild`, and the full parsed record with resolved links for every note that was parsed |
| `sync-run.md` | `sync` | The sync report above |
| `embed-run.md` | `embed` | Notes and chunks changed, vectors reused and embedded, token counts, the model, and the time of each step |
| `pipeline-run.md` | `pipeline` | Each step's result and time, with links to `sync-run.md` and `embed-run.md`, which it writes too |

## Make targets and scripts
One Make target per workflow, not one per subcommand: `make sync`, `make embed`, and `make pipeline` run ingestion, `make serve-api` runs the API, `make serve-mcp` the MCP server and `make inspect-mcp` the MCP Inspector on it, and `make serve-web` runs the web app's dev server (installing its packages first when needed). `make help` lists the rest (setup, Neo4j, tests). The web app's other commands (`npm run build`, `npm run preview`, `npm test`, `npm run gen:api`) run in `web/`, so they get no Make target.

Scripts in `scripts/` are thin wrappers that run the CLI from the repository's source through `uv run`; the vault path is passed with `--vault`, never written into a script.
