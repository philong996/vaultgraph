// Every note-to-note edge whose two ends are both in $paths.
MATCH (a:Note)-[r]->(b:Note)
WHERE a.path IN $paths AND b.path IN $paths
RETURN a.path AS source, type(r) AS type, b.path AS target
ORDER BY source, type, target;
