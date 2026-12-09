// One note for the blocks view: whether it exists, its entity, and its block chunks in order.
OPTIONAL MATCH (n:Note {path: $path})
OPTIONAL MATCH (c:Block)-[:PART_OF]->(n)
WITH n, c ORDER BY c.order
RETURN n IS NOT NULL AS found,
       [l IN labels(n) WHERE l <> 'Note'][0] AS label,
       [x IN collect(c) | {block: x.block, heading_path: x.heading_path, text: x.text,
                           text_tokens: x.text_tokens, link_keys: x.link_keys}] AS chunks
