// Every note.
MATCH (n:Note)
RETURN n.path AS path, n.title AS title, [l IN labels(n) WHERE l <> 'Note'][0] AS label, n.subtype AS subtype
ORDER BY path;
