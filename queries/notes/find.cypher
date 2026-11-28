// Notes whose title contains $q (a text.key()): titles starting with it first, then the most linked-to.
MATCH (n:Note)
WHERE n.title_key CONTAINS $q
RETURN n.path AS path, n.title AS title, [l IN labels(n) WHERE l <> 'Note'][0] AS label, n.subtype AS subtype
ORDER BY CASE WHEN n.title_key STARTS WITH $q THEN 0 ELSE 1 END, COUNT { (n)<--(:Note) } DESC, n.title
LIMIT $limit;
