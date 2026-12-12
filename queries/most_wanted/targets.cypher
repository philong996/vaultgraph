// Most-wanted notes: link targets that don't exist yet, with the notes that link to them.
MATCH (n:Note)
UNWIND n.unresolved_targets AS target
WITH target, n.path AS source ORDER BY source
WITH target, collect(source) AS sources
RETURN target, size(sources) AS notes, sources
ORDER BY notes DESC, target;
