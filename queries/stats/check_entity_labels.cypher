// Check: every note has exactly one entity label.
MATCH (n:Note)
WITH n, [l IN labels(n) WHERE l IN ['Evergreen', 'Literature', 'Reference', 'Artifact']] AS entity
WHERE size(entity) <> 1
RETURN n.path AS path, labels(n) AS labels
ORDER BY path;
