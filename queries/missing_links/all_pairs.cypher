// For every chunk, its nearest chunks of other notes: the best chunk pair of each
// directed note pair. Linked pairs are kept and marked, for the evaluation.
MATCH (a:Note)<-[:PART_OF]-(c:Chunk)
CALL db.index.vector.queryNodes('chunk_embedding', $k, c.embedding) YIELD node, score
MATCH (node)-[:PART_OF]->(b:Note)
WHERE b <> a
WITH a, b, c, node, score ORDER BY score DESC
WITH a, b, collect({score: score, from: c.uid, to: node.uid})[0] AS best
RETURN a.path AS a, b.path AS b, best.score AS score, best.from AS a_chunk, best.to AS b_chunk,
       EXISTS { (a)--(b) } AS linked
