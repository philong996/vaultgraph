// Every chunk matching a full-text query (as in text.cypher), kept when its note is of one
// type and subtype ($type, $subtype: null for any; the subtype lowercased).
CALL db.index.fulltext.queryNodes('chunk_plain', $query) YIELD node, score
MATCH (node)-[:PART_OF]->(n:Note)
WHERE ($type IS NULL OR $type IN labels(n)) AND ($subtype IS NULL OR toLower(n.subtype) = $subtype)
RETURN n.path AS path, node.uid AS uid, node.heading_path AS heading_path, node.text AS text, score
ORDER BY score DESC;
