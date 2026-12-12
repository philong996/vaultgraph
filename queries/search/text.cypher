// Chunks matching a full-text query (escaped and without accents, by lucene_query()), with their note.
CALL db.index.fulltext.queryNodes('chunk_plain', $query, {limit: $k}) YIELD node, score
MATCH (node)-[:PART_OF]->(n:Note)
RETURN n.path AS path, node.uid AS uid, node.heading_path AS heading_path, node.text AS text, score
ORDER BY score DESC;
