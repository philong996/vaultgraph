// The old chunks of the notes being rewritten.
UNWIND $paths AS path
MATCH (c:Chunk)-[:PART_OF]->(:Note {path: path})
DETACH DELETE c
RETURN count(*) AS n
