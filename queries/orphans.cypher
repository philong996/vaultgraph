// Orphan notes: no edge to or from another note.
MATCH (n:Note)
WHERE NOT (n)--(:Note)
RETURN n.path AS path, [l IN labels(n) WHERE l <> 'Note'][0] AS label, n.subtype AS subtype,
       n.word_count AS words, n.is_empty AS empty
ORDER BY words DESC, path;
