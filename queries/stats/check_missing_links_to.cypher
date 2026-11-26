// Check: every typed relation and frontmatter edge comes with a :LINKS_TO.
MATCH (a:Note)-[r]->(b:Note)
WHERE type(r) <> 'LINKS_TO' AND NOT (a)-[:LINKS_TO]->(b)
RETURN a.path AS source, type(r) AS type, b.path AS target
ORDER BY source, type, target;
