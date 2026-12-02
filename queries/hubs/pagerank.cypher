// PageRank weighted by link count. Notes with chapters link to every chapter, so they are left out.
// in_links counts direct backlinks; reach_2 and reach_3 count the distinct notes that reach the note
// within 2 and 3 LINKS_TO hops. They are counted after LIMIT, so only for the rows returned.
CALL gds.pageRank.stream($graph, {relationshipWeightProperty: $weight})
YIELD nodeId, score
WITH gds.util.asNode(nodeId) AS n, score
WHERE NOT (n)-[:HAS_CHAPTER]->()
WITH n, score
ORDER BY score DESC, n.path
LIMIT $limit
CALL (n) {
  OPTIONAL MATCH (m:Note)-[:LINKS_TO*1..2]->(n) WHERE m <> n
  RETURN count(DISTINCT m) AS reach_2
}
CALL (n) {
  OPTIONAL MATCH (m:Note)-[:LINKS_TO*1..3]->(n) WHERE m <> n
  RETURN count(DISTINCT m) AS reach_3
}
RETURN n.path AS path, [l IN labels(n) WHERE l <> 'Note'][0] AS label, score,
       COUNT { (n)<-[:LINKS_TO]-(:Note) } AS in_links, reach_2, reach_3
ORDER BY score DESC, path;
