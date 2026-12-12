// Whether a note exists, and whether it has chunks.
OPTIONAL MATCH (n:Note {path: $path})
OPTIONAL MATCH (n)<-[:PART_OF]-(c:Chunk)
RETURN n IS NOT NULL AS found, count(c) > 0 AS embedded
