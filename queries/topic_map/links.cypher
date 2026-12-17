// Every edge between two different notes, of every type.
MATCH (a:Note)-[r]->(b:Note)
WHERE a <> b
RETURN a.path AS source, b.path AS target, type(r) AS type
ORDER BY source, target, type;
