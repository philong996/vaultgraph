// Constraints and indexes. Unlike the other files in queries/, this one is several
// statements, applied whole and in order by graph/schema.py (`vaultgraph schema`,
// and on every `sync` and `embed`); each is IF NOT EXISTS or IF EXISTS, so re-running is safe.
// The vector index is not here: its size comes from config.yaml, so `embed` creates it
// (queries/embed/create_vector_index.cypher).

// Domain graph (Phase 2). Later phases add their own statements.
CREATE CONSTRAINT note_path IF NOT EXISTS FOR (n:Note) REQUIRE n.path IS UNIQUE;
CREATE INDEX note_title_key IF NOT EXISTS FOR (n:Note) ON (n.title_key);

// Lexical graph (Phase 4).
CREATE CONSTRAINT chunk_uid IF NOT EXISTS FOR (c:Chunk) REQUIRE c.uid IS UNIQUE;
CREATE FULLTEXT INDEX chunk_text IF NOT EXISTS FOR (c:Chunk) ON EACH [c.text];
