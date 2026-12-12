// Every edge ($types) between the two notes of each step, whichever way it was written.
UNWIND $steps AS step
MATCH (x:Note {path: step[0]})-[r]-(y:Note {path: step[1]})
WHERE type(r) IN $types
RETURN step[0] AS a, step[1] AS b, type(r) AS type,
       startNode(r).path AS source, endNode(r).path AS target,
       r.evidence AS evidence, coalesce(r.sections, []) AS sections
ORDER BY a, b, type, source;
