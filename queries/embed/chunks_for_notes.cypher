// Stored vectors of the given notes, so unchanged chunk text reuses its vector.
UNWIND $paths AS path
MATCH (c:Chunk)-[:PART_OF]->(:Note {path: path})
RETURN path, c.text_hash AS text_hash, c.embedding AS embedding
