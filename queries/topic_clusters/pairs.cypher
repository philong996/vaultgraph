// Every pair of linked notes once, whatever edges join them.
MATCH (a:Note)-->(b:Note)
WHERE a <> b
RETURN DISTINCT CASE WHEN a.path < b.path THEN a.path ELSE b.path END AS a,
                CASE WHEN a.path < b.path THEN b.path ELSE a.path END AS b;
