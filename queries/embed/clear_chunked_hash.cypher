MATCH (n:Note)
WHERE n.chunked_hash IS NOT NULL
REMOVE n.chunked_hash
RETURN count(*) AS n
