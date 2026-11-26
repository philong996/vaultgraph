// Every note-to-note edge comes from a link in its source note, so all are rebuilt.
UNWIND $paths AS path
MATCH (:Note {path: path})-[r]->(:Note)
DELETE r
