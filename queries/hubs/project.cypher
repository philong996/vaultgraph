// Temporary in-memory graph for PageRank; dropped by hubs/drop.cypher.
CALL gds.graph.project($graph, 'Note', {LINKS_TO: {properties: 'count'}})
YIELD graphName
RETURN graphName;
