// Reading gap: Literature notes with no linked Evergreen note, in either direction, and
// every Literature note with blocks (from its Content), to review block by block.
// `blocks` counts its blocks (the parts of a split block are one block); `linked_blocks`
// those whose links point at a note of the $to entities (blocks.to), as the note page counts them.
MATCH (l:Literature)
OPTIONAL MATCH (c:Block)-[:PART_OF]->(l)
WITH l, c.block AS block,
     collect(c IS NOT NULL AND EXISTS {
       MATCH (t:Note) WHERE t.title_key IN c.link_keys AND any(x IN labels(t) WHERE x IN $to)
     }) AS linked
WITH l, count(block) AS blocks, sum(CASE WHEN any(x IN linked WHERE x) THEN 1 ELSE 0 END) AS linked_blocks
WHERE blocks > 0 OR NOT (l)--(:Evergreen)
RETURN l.path AS path, l.subtype AS subtype, l.status AS status, l.word_count AS words, l.is_empty AS empty,
       blocks, linked_blocks
ORDER BY words DESC, path;
