// Removed notes, with every edge attached to them. Phase 4: also delete their :Chunk nodes.
UNWIND $paths AS path
MATCH (n:Note {path: path})
DETACH DELETE n
