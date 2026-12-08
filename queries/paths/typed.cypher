// One shortest path between two notes over typed relations and frontmatter edges only
// ($types without LINKS_TO), in either direction, as a chain of notes. Bound as in shortest.cypher.
MATCH (a:Note {path: $a}), (b:Note {path: $b})
MATCH p = shortestPath((a)-[*..12]-(b))
WHERE all(r IN relationships(p) WHERE type(r) IN $types)
RETURN [n IN nodes(p) | n.path] AS chain;
