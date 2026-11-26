// Domain graph (Phase 2). Later phases add their own statements.
CREATE CONSTRAINT note_path IF NOT EXISTS FOR (n:Note) REQUIRE n.path IS UNIQUE;
CREATE INDEX note_title_key IF NOT EXISTS FOR (n:Note) ON (n.title_key);
