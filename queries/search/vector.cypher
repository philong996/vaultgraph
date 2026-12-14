// Nearest chunks to a query vector, with their note. The index finds the candidates; its
// scores are approximate (it quantizes vectors), so each is scored again exactly, on the
// same scale as a filtered search (vector_kind.cypher).
CALL db.index.vector.queryNodes('chunk_embedding', $k, $vector) YIELD node
MATCH (node)-[:PART_OF]->(n:Note)
WITH n, node, vector.similarity.cosine(node.embedding, $vector) AS score
RETURN n.path AS path, node.uid AS uid, node.heading_path AS heading_path, node.text AS text, score
ORDER BY score DESC
