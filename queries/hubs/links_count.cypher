// Nothing to rank without LINKS_TO edges (and GDS can't project a missing type).
MATCH (:Note)-[r:LINKS_TO]->(:Note)
RETURN count(r) AS links;
