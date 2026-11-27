// `{dimensions}` is replaced by an int from embedding.dimensions before running:
// index options are written as text, not passed as a parameter.
CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS
FOR (c:Chunk) ON c.embedding
OPTIONS {indexConfig: {`vector.dimensions`: {dimensions}, `vector.similarity_function`: 'cosine'}}
