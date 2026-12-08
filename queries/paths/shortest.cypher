// The shortest paths between two notes over the note-to-note edges ($types), in either
// direction, as distinct chains of notes. The bound, 12, is paths.search_hops: Cypher can't
// take it as a parameter, so config.py checks the setting against it.
MATCH (a:Note {path: $a}), (b:Note {path: $b})
MATCH p = allShortestPaths((a)-[*..12]-(b))
WHERE all(r IN relationships(p) WHERE type(r) IN $types)
WITH DISTINCT [n IN nodes(p) | n.path] AS chain
RETURN chain
LIMIT $limit;
