// A lead-to B, B lead-to C  =>  candidate: A lead-to C.
MATCH (a:Note)-[:LEAD_TO]->(b:Note)-[:LEAD_TO]->(c:Note)
WHERE a <> c AND NOT (a)-[:LEAD_TO]->(c)
RETURN DISTINCT a.path AS a, b.path AS b, c.path AS c
ORDER BY a, c, b;
