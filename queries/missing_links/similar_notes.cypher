// The notes nearest to one note, by its chunks' vectors, with the chunk pair behind each score.
MATCH (a:Note {path: $path})<-[:PART_OF]-(c:Chunk)
CALL db.index.vector.queryNodes('chunk_embedding', $k, c.embedding) YIELD node, score
MATCH (node)-[:PART_OF]->(b:Note)
WHERE b <> a
WITH a, b, score, c, node ORDER BY score DESC
WITH a, b, collect({score: score, from: c, to: node})[0] AS best
RETURN b.path AS path, [l IN labels(b) WHERE l <> 'Note'][0] AS label, b.subtype AS subtype,
       best.score AS score,
       best.from.heading_path AS from_heading, best.from.text AS from_text,
       best.to.heading_path AS to_heading, best.to.text AS to_text,
       EXISTS { (a)--(b) } AS linked
ORDER BY score DESC
LIMIT $limit
