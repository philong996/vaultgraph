// The notes a block's links point at, by title key, with the score of the target's
// closest chunk to each block chunk: the exact score, as blocks/nearest.cypher computes it.
// A key with no note at all comes back with no path: the link is unresolved.
UNWIND $rows AS row
MATCH (c:Block)-[:PART_OF]->(:Note {path: row.source})
WHERE c.block = row.block
UNWIND c.link_keys AS k
OPTIONAL MATCH (t:Note {title_key: k})
OPTIONAL MATCH (tc:Chunk)-[:PART_OF]->(t)
WITH row, c, k, t, tc, CASE WHEN tc IS NULL THEN null ELSE vector.similarity.cosine(c.embedding, tc.embedding) END AS score
ORDER BY score DESC
WITH row, k, t, collect({score: score, heading: tc.heading_path, text: tc.text})[0] AS best
RETURN row.source AS source, row.block AS block, k AS key, t.path AS path,
       [l IN labels(t) WHERE l <> 'Note'][0] AS label, t.is_empty AS empty,
       best.score AS score, best.heading AS heading, best.text AS text
