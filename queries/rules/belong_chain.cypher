// A belong-to B, B belong-to C  =>  candidate: A belong-to C.
MATCH (a:Note)-[:BELONG_TO]->(b:Note)-[:BELONG_TO]->(c:Note)
WHERE a <> c AND NOT (a)-[:BELONG_TO]->(c)
RETURN DISTINCT a.path AS a, b.path AS b, c.path AS c
ORDER BY a, c, b;
