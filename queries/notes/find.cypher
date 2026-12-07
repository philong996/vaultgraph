// Every note's title and aliases, for find_notes(), which matches the query's words in
// Python: accents and word order are not something Cypher can ignore without APOC.
MATCH (n:Note)
RETURN n.path AS path, n.title AS title, [l IN labels(n) WHERE l <> 'Note'][0] AS label, n.subtype AS subtype,
       coalesce(n.aliases, []) AS aliases, COUNT { (n)<--(:Note) } AS in_links;
