// Orphan notes: no edge to or from another note. $type and $subtype (null for any; the
// subtype lowercased) keep one kind of note.
MATCH (n:Note)
WHERE NOT (n)--(:Note)
  AND ($type IS NULL OR $type IN labels(n)) AND ($subtype IS NULL OR toLower(n.subtype) = $subtype)
RETURN n.path AS path, [l IN labels(n) WHERE l <> 'Note'][0] AS label, n.subtype AS subtype,
       n.word_count AS words, n.is_empty AS empty
ORDER BY words DESC, path;
