// Hierarchy edges: child -[:BELONG_TO|INSTANCE_OF|CONTRIBUTE_TO]-> parent. Trees and problems are built in Python.
MATCH (c:Note)-[r:BELONG_TO|INSTANCE_OF|CONTRIBUTE_TO]->(p:Note)
RETURN c.path AS child, type(r) AS relation, p.path AS parent
ORDER BY parent, child, relation;
