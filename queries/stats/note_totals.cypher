MATCH (n:Note)
RETURN count(n) AS notes,
       count(CASE WHEN n.is_empty THEN 1 END) AS empty_notes;
