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
// Words search runs over text_plain, the chunk text without accents (text.plain()),
// so "ca phe" finds "cà phê". Folding is done in Python because Neo4j's folding
// analyzer also drops English stop words, which would drop Vietnamese syllables
// such as "bút", "ít", "bé" once their accents are gone. This index keeps every word.
// It replaced chunk_text, over the accented text; the DROP removes that from older graphs.
DROP INDEX chunk_text IF EXISTS;
CREATE FULLTEXT INDEX chunk_plain IF NOT EXISTS FOR (c:Chunk) ON EACH [c.text_plain]
  OPTIONS {indexConfig: {`fulltext.analyzer`: 'standard-no-stop-words'}};
