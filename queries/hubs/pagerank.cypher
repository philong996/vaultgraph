// PageRank weighted by link count. Notes with chapters link to every chapter, so they are left out.
CALL gds.pageRank.stream($graph, {relationshipWeightProperty: $weight})
YIELD nodeId, score
WITH gds.util.asNode(nodeId) AS n, score
WHERE NOT (n)-[:HAS_CHAPTER]->()
RETURN n.path AS path, [l IN labels(n) WHERE l <> 'Note'][0] AS label, score,
       COUNT { (n)<-[:LINKS_TO]-(:Note) } AS in_links
ORDER BY score DESC, path
LIMIT $limit;
