// Mark notes as chunked at this body_hash with these chunking settings, including notes that got no chunks.
UNWIND $rows AS row
MATCH (n:Note {path: row.path})
SET n.chunked_hash = row.body_hash, n.chunked_with = $chunked_with
RETURN count(*) AS n
