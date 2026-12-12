// Nearest chunks to a query vector, with their note.
CALL db.index.vector.queryNodes('chunk_embedding', $k, $vector) YIELD node, score
MATCH (node)-[:PART_OF]->(n:Note)
RETURN n.path AS path, node.uid AS uid, node.heading_path AS heading_path, node.text AS text, score
ORDER BY score DESC
