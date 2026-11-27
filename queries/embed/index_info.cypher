// The vector index's dimension; no row when the index doesn't exist.
SHOW VECTOR INDEXES YIELD name, options
WHERE name = 'chunk_embedding'
RETURN options.indexConfig['vector.dimensions'] AS dimensions
