// Short references to notes by path: the center of a neighbourhood.
UNWIND $paths AS p
MATCH (n:Note {path: p})
RETURN n.path AS path, n.title AS title, [l IN labels(n) WHERE l <> 'Note'][0] AS label, n.subtype AS subtype;
