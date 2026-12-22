// How often each linked note is on the shortest paths between two others: exact, every link one
// step. The graph's weights are left out, as GDS reads a weight as a distance. One thread, so a
// rerun gives the same scores.
CALL gds.betweenness.stream($graph, {concurrency: 1})
YIELD nodeId, score
RETURN gds.util.asNode(nodeId).path AS path, score
ORDER BY path;
