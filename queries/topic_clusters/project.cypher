// Temporary in-memory graph for Leiden and for bridge notes; dropped by gds/drop.cypher.
// Two linked notes are one undirected pair, however many edges join them: at $typed_weight
// when any of them is a typed relation ($typed: the types of relations.vocabulary), else at 1.
// With $paths, only those notes and the links between them: one topic, to split it.
// The order of the pairs changes what Leiden finds, so they are sorted.
MATCH (a:Note)-[r]->(b:Note)
WHERE a <> b AND ($paths IS NULL OR (a.path IN $paths AND b.path IN $paths))
WITH CASE WHEN a.path < b.path THEN a ELSE b END AS x,
     CASE WHEN a.path < b.path THEN b ELSE a END AS y,
     max(CASE WHEN type(r) IN $typed THEN $typed_weight ELSE 1.0 END) AS weight
ORDER BY x.path, y.path
WITH gds.graph.project($graph, x, y, {relationshipProperties: {weight: weight}},
                       {undirectedRelationshipTypes: ['*']}) AS g
RETURN g.nodeCount AS notes, g.relationshipCount AS relationships;
