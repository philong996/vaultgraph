// What `embed` needs per note: a note is chunked again when chunked_hash != body_hash,
// or when chunked_with (the chunking settings its chunks were built with) is not the current one.
MATCH (n:Note)
RETURN n.path AS path, n.body_hash AS body_hash, n.chunked_hash AS chunked_hash, n.chunked_with AS chunked_with
