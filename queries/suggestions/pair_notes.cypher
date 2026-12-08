// The two notes of a pair, and whether an edge of any type joins them.
OPTIONAL MATCH (a:Note {path: $a})
OPTIONAL MATCH (b:Note {path: $b})
RETURN a IS NOT NULL AS a_found, b IS NOT NULL AS b_found,
       [l IN labels(a) WHERE l <> 'Note'][0] AS a_label, a.subtype AS a_subtype,
       [l IN labels(b) WHERE l <> 'Note'][0] AS b_label, b.subtype AS b_subtype,
       CASE WHEN a IS NULL OR b IS NULL THEN false ELSE EXISTS { (a)--(b) } END AS linked
