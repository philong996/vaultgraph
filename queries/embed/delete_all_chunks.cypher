// --rebuild: every chunk goes, and every note is chunked again.
MATCH (c:Chunk)
DETACH DELETE c
RETURN count(*) AS n
