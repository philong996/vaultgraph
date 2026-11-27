// Domain graph (Phase 2). Later phases add their own statements.
CREATE CONSTRAINT note_path IF NOT EXISTS FOR (n:Note) REQUIRE n.path IS UNIQUE;
CREATE INDEX note_title_key IF NOT EXISTS FOR (n:Note) ON (n.title_key);

// Lexical graph (Phase 4). The vector index depends on embedding.dimensions,
// so `vaultgraph embed` creates it (queries/embed/create_vector_index.cypher).
CREATE CONSTRAINT chunk_uid IF NOT EXISTS FOR (c:Chunk) REQUIRE c.uid IS UNIQUE;
CREATE FULLTEXT INDEX chunk_text IF NOT EXISTS FOR (c:Chunk) ON EACH [c.text];
