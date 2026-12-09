// New chunks with their :PART_OF and vector. The vector is set by the procedure,
// which stores it as a float array the vector index accepts. A chunk with a
// `block` (from a chunking.split_by_block section) is also a :Block.
UNWIND $rows AS row
MATCH (n:Note {path: row.path})
CREATE (c:Chunk {uid: row.uid})
SET c.section = row.section,
    c.heading_path = row.heading_path,
    c.order = row.order,
    c.text = row.text,
    c.text_plain = row.text_plain,
    c.text_hash = row.text_hash,
    c.tokens = row.tokens,
    c.model = $model,
    c.embedded_at = $embedded_at
FOREACH (_ IN CASE WHEN row.block IS NULL THEN [] ELSE [1] END |
  SET c:Block, c.block = row.block, c.text_tokens = row.text_tokens, c.link_keys = row.link_keys)
CREATE (c)-[:PART_OF]->(n)
WITH c, row
CALL db.create.setNodeVectorProperty(c, 'embedding', row.embedding)
RETURN count(*) AS n
