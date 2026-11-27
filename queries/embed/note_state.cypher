// What `embed` needs per note: a note is chunked again when chunked_hash != body_hash.
MATCH (n:Note)
RETURN n.path AS path, n.body_hash AS body_hash, n.chunked_hash AS chunked_hash
