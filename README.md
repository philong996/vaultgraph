# vaultgraph

GraphRAG over an Obsidian vault, with Neo4j holding the graph and the vectors.
Design documents live in `docs/` (the phases in `docs/project-plan.md`, the
components in `docs/architecture.md`, the CLI in `docs/cli.md`, the API in
`docs/backend.md`, the MCP server in `docs/mcp.md`, the web app in `docs/frontend.md` and `docs/ui-design.md`).

## Setup (Phase 0)

```sh
uv sync                       # Python deps (add `--extra embed` for Phase 4)
cp .env.example .env          # then set NEO4J_PASSWORD and VAULTGRAPH_VAULT_PATH
docker compose up -d          # Neo4j 5 + APOC + GDS on :7474 / :7687
uv run vaultgraph config      # check the effective settings
```

`config.yaml` holds the included folders, the exclusions, the
relation vocabulary, the frontmatter fields that become edges, and the
embedding instruction strings.
`VAULTGRAPH_VAULT_PATH` (env or `.env`) sets the vault path; `--vault` overrides it.
The vault is only ever read. All output goes to `output/`.

## Parser and sync (Phase 1)

```sh
uv run vaultgraph parse "Evergreen/<Note>.md"       # one ParsedNote as JSON
uv run vaultgraph sync --offline                    # every note treated as new
uv run vaultgraph sync                              # change detection against Neo4j
uv run vaultgraph sync --full                       # ignore mtime, re-parse and rebuild all
uv run pytest
```

## Graph build (Phase 2)

```sh
make up                       # start Neo4j
make sync-dry-run             # read Neo4j and the vault, write output/, change nothing
make sync                     # load the changes into Neo4j, in one transaction
make test-integration         # needs Docker: syncs the fixture vault into a throwaway Neo4j
```

`sync` stops without writing if it would delete more than 10 notes and more
than 20% of the stored ones (a wrong or empty vault path). Pass
`--allow-deletes` when that is intended. Its report ends with what was written
to Neo4j and how long each step took.

## Run output

The CLI only ingests: it parses the vault, loads Neo4j, and embeds. Graph
health, the knowledge features, and search are read in the web app (see Web UI).

`sync` writes `output/notes.jsonl`: one line per note with `status`
(`new`, `modified`, `unchanged`, `removed`), `rebuild`, and, for every note
that was parsed, the full `note` record with resolved links. It also writes
`output/sync-run.md`: the same report as the terminal, as Markdown, with no
list cut short.

## Chunks and embeddings (Phase 4)

```sh
uv sync --extra embed --extra analytics   # torch, sentence-transformers, tokenizers
uv run vaultgraph sync                     # embed reads the notes Neo4j holds
uv run vaultgraph embed --dry-run          # chunks and tokens that would be embedded
uv run vaultgraph embed                    # chunk and embed new or changed notes (all notes after a chunking change)
uv run pytest -m model                     # smoke test with the real model
```

`embed` is a separate step from `sync`: run `make sync`, then `make embed`,
or `make pipeline` (`vaultgraph pipeline`) for both in one run. The pipeline
hands the notes sync just parsed to embed, skips embed when the delete guard
stops sync, and writes `output/pipeline-run.md` with both steps; if embed
fails, the graph stays synced and the next run catches up.
`make test-model` wraps the smoke test; `--rebuild`
and `--dry-run` stay CLI-only.

The model runs locally from `resources/embedding_models/qwen3-embedding-0.6b/`
(gitignored), a full Hugging Face snapshot of Qwen3-Embedding-0.6B (setup below). It needs an arm64 Python on
Apple Silicon (PyTorch has no macOS x86_64 wheels). `embed` re-embeds only
chunks whose text changed, writes `output/embed-run.md`, and stops if the
stored vectors come from another model or dimension until `--rebuild`.

### Model files

sentence-transformers loads the model from a folder holding the whole snapshot:
the weights, `config.json`, the tokenizer files, `modules.json`
(Transformer → Pooling → Normalize) and `1_Pooling/config.json` (last-token
pooling). Download it once:

```sh
cd resources/embedding_models
uvx --from huggingface_hub hf download Qwen/Qwen3-Embedding-0.6B --local-dir qwen3-embedding-0.6b
```

Loading is offline (`local_files_only`): if a file is missing, `embed` stops
and names it. The check reads the folder's own `modules.json`, so any
sentence-transformers model works.

## Web UI

Two processes on two ports, so run them in two terminals:

```sh
make serve-api                # backend API on http://127.0.0.1:8765 (docs at /docs), restarts on code changes
make serve-web                # web app on http://127.0.0.1:5173, hot reload; needs Node 24
```

`make serve-web` runs `npm install` in `web/` the first time and whenever
`package.json` changes, then `npm run dev`.

For the built app, use `npm run build && npm run preview` in `web/` instead
of `npm run dev`; it serves `web/dist/` on the same port. The app finds the
API through `VITE_API_URL` in `web/.env`, and the API accepts browser requests
only from the origins in `api.cors_origins` in `config.yaml`, so changing
either port means changing both. Both servers listen on `127.0.0.1` only, and
the API is read-only: it never runs `sync` or writes to the vault or Neo4j.

The app's sections are the groups of `docs/feature-map.md` (Home, then
Connect, Understand, Evaluate, Recall), with each built feature as a tab. It
also has a page per note with its edges and a graph of its neighbourhood, and
a graph health page behind the status dot. Vector search
loads the embedding model on its first use (needs `--extra embed`).

```sh
cd web
npm test                      # Vitest + React Testing Library, mocked API
npm run typecheck             # tsc against the types generated from the API
npm run gen:api               # after changing an API response model
```

`web/openapi.json` and `web/src/api/schema.ts` are generated from the API's
response models and committed; `make test` fails when they are out of date.

## MCP server for chat applications

The MCP server gives an agent in a chat application (Claude Code, Claude
Desktop, Kiro, any MCP client) what the graph and the chunk vectors know: how a
note relates to the notes around it, where it sits in the trees, how two notes
connect, graph health, and search by meaning. It is read-only; lists of work
(notes to write, links to add) stay in the web app. Run it as its
own process, like the API, and point the chat applications at its URL:

```sh
make serve-mcp                # http://127.0.0.1:8766/mcp (mcp.port in config.yaml)
make inspect-mcp              # MCP Inspector on that server, to try its tools by hand
```

- Claude Code: `claude mcp add --transport http vaultgraph http://127.0.0.1:8766/mcp`,
  or for one project, a `.mcp.json` in its folder:
  `{"mcpServers": {"vaultgraph": {"type": "http", "url": "http://127.0.0.1:8766/mcp"}}}`
- Claude Desktop: its config file only starts commands, so bridge to the URL
  with `mcp-remote`: `"command": "npx", "args": ["-y", "mcp-remote", "http://127.0.0.1:8766/mcp"]`
  (give the full path to `npx`; Claude Desktop doesn't use your shell's `PATH`).

One server serves every chat session: the embedding model loads on the first
`search` (a few seconds) and is dropped again after `embedding.unload_idle_minutes`
(10 by default) without a search, to free its memory; results follow the latest `sync` and `embed`
without a restart; restart it after changing its code. Neo4j must be running
(`make up`). It listens on `127.0.0.1` only and refuses another Host header or
a browser Origin; it has no authentication, so any program on this machine can
read through it. Ctrl-C stops it within 3 s, even with chat sessions still
connected. Limits and excerpt length are in the `mcp:` block of
`config.yaml`; the tools and their conventions are in `docs/mcp.md`.

It keeps at most `mcp.max_sessions` (10) chat sessions open. A client that
connects when that many are open is refused with a 503, and the server logs
`Refusing to open a new session`, until a session ends: raise the setting or
close chat applications. A session with nothing in flight and no open stream
for `mcp.session_idle_minutes` (10) is closed; its client's next call gets a
404 and has to open a new session. A session that keeps a stream open never
counts as idle, and the server can't end a client's process: a chat
application that keeps one process per chat (Claudian in Obsidian, for one)
can hold its sessions until you quit it.

Run an Obsidian MCP server (e.g. `mcp-obsidian`) beside it: this server
doesn't read notes or search them by words. Its results give each note's vault
path, which the agent reads through the Obsidian server.

A chat application can also start it itself over stdio, without
`make serve-mcp`: `uv run --project <repo> --extra embed vaultgraph mcp` (for
Claude Desktop and Kiro, with `cwd` set to the repo so `config.yaml` and `.env`
are found).

## Test fixtures

`tests/fixtures/vault/` is a small invented vault (gardening, cooking,
astronomy) that copies the real vault's syntax and conventions, not its
content. It is generated by `tests/fixtures/make_fixtures.py`; snapshots of
every parsed note are in `tests/expected/`. After an intended parser change:

```sh
UPDATE_GOLDEN=1 uv run pytest tests/unit/test_golden.py   # then review the diff
```
