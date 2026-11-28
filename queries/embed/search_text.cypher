// Chunks matching a full-text query (already escaped by search_text()), with their note.
CALL db.index.fulltext.queryNodes('chunk_text', $query, {limit: $k}) YIELD node, score
MATCH (node)-[:PART_OF]->(n:Note)
RETURN n.path AS path, node.uid AS uid, node.heading_path AS heading_path, node.text AS text, score
ORDER BY score DESC;
