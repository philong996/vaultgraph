MATCH (:Note)-[r]->(:Note)
RETURN type(r) AS type, count(*) AS edges, sum(coalesce(r.count, 0)) AS link_count
ORDER BY edges DESC, type;
