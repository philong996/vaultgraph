// Chunks written before text_plain existed, for fill_plain().
MATCH (c:Chunk) WHERE c.text_plain IS NULL AND c.text IS NOT NULL
RETURN c.uid AS uid, c.text AS text;
