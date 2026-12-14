// PageRank weighted by link count, over every note. `rank` is the rank in the whole vault;
// $type and $subtype (null for any; the subtype lowercased) then keep one kind of note, so a
// filtered page shows the most central notes of that kind with their vault-wide ranks.
// in_links counts direct backlinks; reach_2 and reach_3 count the distinct notes that reach the note
// within 2 and 3 LINKS_TO hops. They are counted after LIMIT, so only for the rows returned.
CALL gds.pageRank.stream($graph, {relationshipWeightProperty: $weight})
YIELD nodeId, score
WITH gds.util.asNode(nodeId) AS n, score
ORDER BY score DESC, n.path
WITH collect({n: n, score: score}) AS ranked
UNWIND range(0, size(ranked) - 1) AS i
WITH ranked[i].n AS n, ranked[i].score AS score, i + 1 AS rank
WHERE ($type IS NULL OR $type IN labels(n)) AND ($subtype IS NULL OR toLower(n.subtype) = $subtype)
ORDER BY rank
LIMIT $limit
CALL (n) {
  OPTIONAL MATCH (m:Note)-[:LINKS_TO*1..2]->(n) WHERE m <> n
  RETURN count(DISTINCT m) AS reach_2
}
CALL (n) {
  OPTIONAL MATCH (m:Note)-[:LINKS_TO*1..3]->(n) WHERE m <> n
  RETURN count(DISTINCT m) AS reach_3
}
RETURN rank, n.path AS path, [l IN labels(n) WHERE l <> 'Note'][0] AS label, score,
       COUNT { (n)<-[:LINKS_TO]-(:Note) } AS in_links, reach_2, reach_3
ORDER BY rank;
