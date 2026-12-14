// Hierarchy edges: child -[r]-> parent over the configured relations ($types), with each
// note's mtime. Trees, paths, and cycles are built in Python.
MATCH (c:Note)-[r]->(p:Note)
WHERE type(r) IN $types
RETURN c.path AS child, type(r) AS relation, p.path AS parent, c.mtime AS child_mtime, p.mtime AS parent_mtime
ORDER BY parent, child, relation;
