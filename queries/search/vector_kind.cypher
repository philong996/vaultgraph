// Every chunk of the notes of one type and subtype ($type, $subtype: null for any; the
// subtype lowercased), scored exactly against a query vector, with its note.
MATCH (node:Chunk)-[:PART_OF]->(n:Note)
WHERE ($type IS NULL OR $type IN labels(n)) AND ($subtype IS NULL OR toLower(n.subtype) = $subtype)
  AND node.embedding IS NOT NULL
WITH n, node, vector.similarity.cosine(node.embedding, $vector) AS score
RETURN n.path AS path, node.uid AS uid, node.heading_path AS heading_path, node.text AS text, score
ORDER BY score DESC;
