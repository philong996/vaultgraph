// The typed relations written in notes, of the given types, with whether both notes have chunks.
MATCH (a:Note)-[r]->(b:Note)
WHERE type(r) IN $types
RETURN a.path AS a, b.path AS b, type(r) AS type,
       EXISTS { (a)<-[:PART_OF]-(:Chunk) } AND EXISTS { (b)<-[:PART_OF]-(:Chunk) } AS embedded
ORDER BY type, a, b
