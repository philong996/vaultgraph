// What changes when a sync or an embed changes the graph: a cached result is
// stale once any of these differ.
MATCH (n:Note)
WITH max(n.synced_at) AS synced, count(n) AS notes
OPTIONAL MATCH (c:Chunk)
WITH synced, notes, count(c) AS chunks, max(c.embedded_at) AS embedded
RETURN toString(synced) AS synced, notes, COUNT { ()-[]->() } AS edges, chunks, toString(embedded) AS embedded
