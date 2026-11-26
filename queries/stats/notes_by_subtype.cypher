MATCH (n:Note)
UNWIND [l IN labels(n) WHERE l <> 'Note'] AS label
RETURN label, coalesce(n.subtype, '(none)') AS subtype, count(*) AS notes
ORDER BY label, notes DESC, subtype;
