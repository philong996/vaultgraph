// Mark notes as chunked at this body_hash, including notes that got no chunks.
UNWIND $rows AS row
MATCH (n:Note {path: row.path})
SET n.chunked_hash = row.body_hash
RETURN count(*) AS n
