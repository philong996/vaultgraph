// One note: its properties, its note-to-note edges out and in, and its chunk count.
MATCH (n:Note {path: $path})
OPTIONAL MATCH (n)-[r]->(o:Note)
WITH n, collect(CASE WHEN o IS NULL THEN NULL ELSE
  {type: type(r), path: o.path, title: o.title, label: [l IN labels(o) WHERE l <> 'Note'][0], subtype: o.subtype, count: r.count, sections: r.sections}
END) AS out_edges
OPTIONAL MATCH (i:Note)-[r]->(n)
WITH n, out_edges, collect(CASE WHEN i IS NULL THEN NULL ELSE
  {type: type(r), path: i.path, title: i.title, label: [l IN labels(i) WHERE l <> 'Note'][0], subtype: i.subtype, count: r.count, sections: r.sections}
END) AS in_edges
RETURN properties(n) AS props,
       [l IN labels(n) WHERE l <> 'Note'][0] AS label,
       out_edges,
       in_edges,
       COUNT { (:Chunk)-[:PART_OF]->(n) } AS chunks;
