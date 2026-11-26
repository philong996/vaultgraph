MATCH (n:Note)
UNWIND [l IN labels(n) WHERE l <> 'Note'] AS label
RETURN label, count(*) AS notes
ORDER BY label;
