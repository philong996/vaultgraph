// Every chunk of note A against every chunk of note B, with the exact cosine score
// (on the same scale as the vector index's), best first.
MATCH (a:Note {path: $a})<-[:PART_OF]-(ca:Chunk), (b:Note {path: $b})<-[:PART_OF]-(cb:Chunk)
RETURN ca.uid AS a_uid, ca.heading_path AS a_heading, ca.text AS a_text, ca.order AS a_order,
       cb.uid AS b_uid, cb.heading_path AS b_heading, cb.text AS b_text, cb.order AS b_order,
       vector.similarity.cosine(ca.embedding, cb.embedding) AS score
ORDER BY score DESC, a_order, b_order
