// One row per (source, type, target). The caller checks n against the row count.
UNWIND $rows AS row
MATCH (a:Note {path: row.src})
MATCH (b:Note {path: row.dst})
MERGE (a)-[r:$(row.type)]->(b)
SET r = row.props
RETURN count(r) AS n
