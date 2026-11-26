// Check: every note-to-note edge type is LINKS_TO, a vocabulary type, or a frontmatter edge type.
MATCH (a:Note)-[r]->(b:Note)
WHERE NOT type(r) IN $allowed
RETURN type(r) AS type, count(*) AS edges
ORDER BY type;
