// Removed notes, with every edge attached to them, and their :Chunk nodes.
UNWIND $paths AS path
MATCH (n:Note {path: path})
OPTIONAL MATCH (c:Chunk)-[:PART_OF]->(n)
DETACH DELETE c, n
