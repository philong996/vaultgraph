MATCH (n:Note)
WHERE n.chunked_hash IS NOT NULL OR n.chunked_with IS NOT NULL
REMOVE n.chunked_hash, n.chunked_with
RETURN count(*) AS n
