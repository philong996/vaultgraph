// Every note with the facts the notes list shows and filters on.
// links_in / links_out count distinct notes over any edge type; typed counts the
// edges other than LINKS_TO, in either direction.
MATCH (n:Note)
RETURN n.path AS path, n.title AS title, [l IN labels(n) WHERE l <> 'Note'][0] AS label, n.subtype AS subtype,
       coalesce(n.tags, []) AS tags, coalesce(n.word_count, 0) AS words,
       coalesce(n.is_empty, false) AS empty, n.mtime AS mtime,
       COUNT { MATCH (m:Note)-->(n) WHERE m <> n RETURN DISTINCT m } AS links_in,
       COUNT { MATCH (n)-->(m:Note) WHERE m <> n RETURN DISTINCT m } AS links_out,
       COUNT { (n)-[r]-(:Note) WHERE type(r) <> 'LINKS_TO' } AS typed,
       size(coalesce(n.unresolved_targets, [])) AS unresolved,
       COUNT { (:Chunk)-[:PART_OF]->(n) } AS chunks
ORDER BY n.path;
