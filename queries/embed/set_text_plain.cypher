// The accent-free search text of existing chunks (fill_plain()).
UNWIND $rows AS row
MATCH (c:Chunk {uid: row.uid})
SET c.text_plain = row.text_plain
RETURN count(*) AS n;
