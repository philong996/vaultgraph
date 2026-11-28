// Every note-to-note edge from or to the given notes, with the note on the other end.
// One ring of the breadth-first expansion in notes.neighbourhood().
UNWIND $paths AS p
MATCH (a:Note {path: p})-[r]-(b:Note)
RETURN startNode(r).path AS source, type(r) AS type, endNode(r).path AS target,
       b.path AS other, b.title AS title, [l IN labels(b) WHERE l <> 'Note'][0] AS label, b.subtype AS subtype;
