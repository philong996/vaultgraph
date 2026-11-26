// Worth a look: titles shared by several notes (links resolve to the shortest path).
MATCH (n:Note)
WITH n.title_key AS title_key, collect(n.path) AS paths
WHERE size(paths) > 1
RETURN title_key, paths
ORDER BY title_key;
