# vaultgraph

GraphRAG over an Obsidian vault: a Python package and CLI (`vaultgraph`) that parses the vault, loads it into Neo4j as a graph with chunk embeddings, and serves the results through Markdown reports, a read-only API, and a React web app. The vault's notes are in Vietnamese and English.

## Documents

Read the relevant document before changing an area, and update it when the change alters what it says.

| Document | Holds |
| --- | --- |
| `README.md` | Setup and the commands |
| `docs/project-plan.md` | The phases and what each builds |
| `docs/architecture.md` | Principles, components, feature functions, code structure |
| `docs/cli.md` | The CLI: commands, the sync run, run output, Make targets |
| `docs/backend.md` | The API, and what it shares with the MCP server |
| `docs/mcp.md` | The MCP server: running it, its tools, sessions, settings |
| `docs/frontend.md` | The web app's code: layout, data, shared components |
| `docs/graph-design.md` | The Neo4j schema |
| `docs/feature-map.md` | The planned features, by the job they do |
| `docs/ui-design.md` | The web app's pages: navigation, visual design, what each page shows |
| `specs/` (local only) | Working specs for pieces of work |

`specs/` is gitignored: specs are temporary and get deleted. Never refer to a spec from the repository (code, comments, tests, config, docs, commit messages). Put the decision or reason itself where it is needed; lasting design goes in `docs/`.

## Principles

- **The vault is read-only.** Nothing writes to it.
- **Writes to Neo4j go through the CLI's pipeline commands.** The API and the web app only read.
- **Cypher lives in `.cypher` files under `queries/`**, grouped by the module that runs them, never in Python strings.
- **Each feature is one function** returning typed records. The CLI, the API, and the web app only call it and present the result; no feature logic lives in an interface.
- **Configuration over code**: settings in `config.yaml`, secrets and the vault path in `.env`. No hardcoded paths.
- **Every run is idempotent**, and a schema or data change is applied by the normal commands, so a fresh graph and an existing one end in the same state.
- **Keep the entry points small**: one Make target per workflow, scripts as thin wrappers around the CLI, logic in the package.
- **Text in two languages**: anything that matches or compares what a person types must handle Vietnamese with and without accents.

## Web app

- The API and the web app run as two processes on two ports (see `README.md`).
- The web app's types are generated from the API's response models. After changing a response model, regenerate them (`npm run gen:api` in `web/`); a test fails when they are stale.
- Navigation follows `docs/feature-map.md`: a new feature goes where the feature map puts it, as a tab in `web/src/sections.ts` with a `description`: one short sentence on what the feature is for, from its question in the feature map. Home and the tab's tooltip show it.

## Before calling work done

- Run the unit tests, the integration tests (they need Docker), and the web app's tests and type check (commands in `README.md`).
- Check the result against the real vault, and make sure numbers agree wherever the same thing is counted in two places.
- Ask before running anything that changes the user's Neo4j or vault data.

## Git

- Commit only when asked, on `main`. Keep each commit to one change.
- Commit messages are concise: a one-line imperative subject, plus a short body only when the reason isn't obvious from the diff.
