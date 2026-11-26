// Open questions: Evergreen `question` notes with no linked Evergreen `argument` or `theory` note.
MATCH (q:Evergreen {subtype: 'question'})
WHERE NOT EXISTS { (q)--(a:Evergreen) WHERE a.subtype IN ['argument', 'theory'] }
RETURN q.path AS path, COUNT { (q)--(:Note) } AS links, q.word_count AS words
ORDER BY links DESC, path;
