// For each block chunk of the given notes: its nearest chunks among the notes of the
// $to entities, best chunk per note. The vector index can't filter by label, so it is
// asked for $neighbours chunks and the others are dropped here. The index only finds the
// candidates: its scores are approximate (the index quantizes vectors), so each is scored
// again exactly, on the same scale as the linked notes' scores (blocks/linked.cypher).
UNWIND $paths AS path
MATCH (c:Block)-[:PART_OF]->(n:Note {path: path})
CALL db.index.vector.queryNodes('chunk_embedding', $neighbours, c.embedding) YIELD node
MATCH (node)-[:PART_OF]->(t:Note)
WHERE t <> n AND any(l IN labels(t) WHERE l IN $to)
WITH n, c, t, node, vector.similarity.cosine(c.embedding, node.embedding) AS score
ORDER BY score DESC
WITH n, c, t, collect({score: score, heading: node.heading_path, text: node.text})[0] AS best
RETURN n.path AS source, c.block AS block, t.path AS path, [l IN labels(t) WHERE l <> 'Note'][0] AS label,
       t.is_empty AS empty, best.score AS score, best.heading AS heading, best.text AS text
