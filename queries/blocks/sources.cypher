// Every note of the $labels entities (blocks.from) that has block chunks, for the evaluation.
MATCH (c:Block)-[:PART_OF]->(n:Note)
WHERE any(l IN labels(n) WHERE l IN $labels)
RETURN DISTINCT n.path AS path
ORDER BY path
