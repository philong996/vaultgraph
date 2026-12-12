// The notes of the paths, and of the two ends: what each is, and whether it has any
// note-to-note edge ($types). A path missing from the result is not a note.
UNWIND $paths AS path
MATCH (n:Note {path: path})
RETURN n.path AS path, n.title AS title, [l IN labels(n) WHERE l <> 'Note'][0] AS label, n.subtype AS subtype,
       EXISTS { (n)-[r]-(:Note) WHERE type(r) IN $types } AS linked;
