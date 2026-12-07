// Every note-to-note edge with its two notes, by type, then source, then target.
// typed_pair (LINKS_TO only): a typed relation or frontmatter edge joins the same
// two notes in the same direction, so this plain link comes with it.
MATCH (a:Note)-[r]->(b:Note)
RETURN a.path AS source, [l IN labels(a) WHERE l <> 'Note'][0] AS source_label, a.subtype AS source_subtype,
       type(r) AS type,
       b.path AS target, [l IN labels(b) WHERE l <> 'Note'][0] AS target_label, b.subtype AS target_subtype,
       r.count AS count, coalesce(r.sections, []) AS sections, r.evidence AS evidence,
       CASE WHEN type(r) = 'LINKS_TO'
            THEN EXISTS { (a)-[t]->(b) WHERE type(t) <> 'LINKS_TO' } END AS typed_pair
ORDER BY type, source, target;
