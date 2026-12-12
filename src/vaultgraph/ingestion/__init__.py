"""The write path: everything the CLI runs to bring Neo4j in step with the vault.

- `sync`: `scanner` lists the files, `changes` compares them with Neo4j, `parser`
  reads each note, `resolver` resolves its links (`parse` runs these four), then
  `rows`, `schema`, and `loader` write the notes and edges.
- `embed`: `chunker` and `tokens` cut the notes into chunks, and `chunks` writes
  them with their vectors.
- `flow`: `vaultgraph pipeline`, sync then embed.

Only the CLI imports this package; the read path is `features`, and what both
share is in `graph` (Neo4j) and `embedding` (the model).
"""
