// The chunks behind the listed pairs, with their notes' label and subtype.
UNWIND $uids AS uid
MATCH (c:Chunk {uid: uid})-[:PART_OF]->(n:Note)
RETURN c.uid AS uid, c.heading_path AS heading, c.text AS text,
       [l IN labels(n) WHERE l <> 'Note'][0] AS label, n.subtype AS subtype
