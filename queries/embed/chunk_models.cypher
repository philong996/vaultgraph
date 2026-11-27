// Model ids of the stored chunks, for the model check. Chunks without one
// (not written by `embed`) are left to the orphan sweep.
MATCH (c:Chunk)
WHERE c.model IS NOT NULL
RETURN c.model AS model, count(*) AS chunks
