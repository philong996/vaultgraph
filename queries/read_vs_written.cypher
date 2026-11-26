// Reading gap: Literature notes with no linked Evergreen note, in either direction.
MATCH (l:Literature)
WHERE NOT (l)--(:Evergreen)
RETURN l.path AS path, l.subtype AS subtype, l.status AS status, l.word_count AS words, l.is_empty AS empty
ORDER BY words DESC, path;
