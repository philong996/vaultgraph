// Sync state: what was loaded before, per note. Used by sync.changes.
MATCH (n:Note)
// Any edge to a note: every note-to-note edge comes from a link written in the note.
OPTIONAL MATCH (n)-->(t:Note)
RETURN n.path AS path,
       n.mtime AS mtime,
       n.body_hash AS body_hash,
       n.title_key AS title_key,
       coalesce(n.unresolved_targets, []) AS unresolved_targets,
       collect(DISTINCT t.path) AS links_to;
