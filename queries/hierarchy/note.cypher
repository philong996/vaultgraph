// The note at $path, if there is one: no row when there isn't.
MATCH (n:Note {path: $path})
RETURN n.path AS path;
