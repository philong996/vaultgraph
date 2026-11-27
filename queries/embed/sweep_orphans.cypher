// Safety net: chunks whose note is gone.
MATCH (c:Chunk)
WHERE NOT (c)-[:PART_OF]->(:Note)
DETACH DELETE c
RETURN count(*) AS n
