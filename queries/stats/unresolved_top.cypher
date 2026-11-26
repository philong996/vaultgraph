// Most-wanted notes: targets of links to notes that don't exist yet.
MATCH (n:Note)
UNWIND n.unresolved_targets AS target
RETURN target, count(n) AS notes
ORDER BY notes DESC, target
LIMIT $limit;
