// The group each note falls in. One thread and a fixed seed, so a rerun on the same graph gives
// the same groups. The ids mean nothing outside one run.
CALL gds.leiden.stream($graph, {
  relationshipWeightProperty: 'weight', gamma: $gamma, randomSeed: $seed, concurrency: 1
})
YIELD nodeId, communityId
RETURN gds.util.asNode(nodeId).path AS path, communityId AS community
ORDER BY path;
