// Sync state: what was loaded before, per note. Used by sync.changes.
MATCH (n:Note)
// Frontmatter edges are included because they don't create a :LINKS_TO.
OPTIONAL MATCH (n)-[:LINKS_TO|AUTHORED_BY|INVOLVES]->(t:Note)
RETURN n.path AS path,
       n.mtime AS mtime,
       n.body_hash AS body_hash,
       n.title_key AS title_key,
       coalesce(n.unresolved_targets, []) AS unresolved_targets,
       collect(DISTINCT t.path) AS links_to;
