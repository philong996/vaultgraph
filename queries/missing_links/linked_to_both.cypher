// Notes with an edge to both A and B, either way, with each of those links as written
// (source -> target), so the page can say which note links to which. Every typed relation
// also has a LINKS_TO; that one is left out where a typed edge joins the same two notes.
MATCH (a:Note {path: $a})-[ra]-(n:Note)-[rb]-(b:Note {path: $b})
WHERE n <> a AND n <> b
WITH n, collect(DISTINCT ra) AS ras, collect(DISTINCT rb) AS rbs
WITH n, ras + rbs AS rels
WITH n, [r IN rels WHERE type(r) <> 'LINKS_TO'
         OR NONE(t IN rels WHERE type(t) <> 'LINKS_TO' AND startNode(t) = startNode(r) AND endNode(t) = endNode(r))] AS rels
RETURN n.path AS path, [l IN labels(n) WHERE l <> 'Note'][0] AS label,
       [r IN rels | {source: startNode(r).path, target: endNode(r).path, type: type(r),
                    source_label: [l IN labels(startNode(r)) WHERE l <> 'Note'][0],
                    target_label: [l IN labels(endNode(r)) WHERE l <> 'Note'][0]}] AS edges
ORDER BY path
