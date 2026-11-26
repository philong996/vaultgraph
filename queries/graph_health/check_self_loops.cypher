// Check: no note links to itself.
MATCH (n:Note)-[r]->(n)
RETURN n.path AS path, type(r) AS type
ORDER BY path, type;
