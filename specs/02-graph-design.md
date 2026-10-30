# Graph design (Neo4j)

The Neo4j schema for the vault graph. It follows `00-vault-information.md` (what the vault contains) and `01-project-plan.md` (when each part gets built).

## Design rules
1. **The vault is the source of truth.** Every note-to-note edge in the main graph comes from something written in a note. Machine output (vector, rule, or LLM suggestions) lives in `:Suggestion` nodes until it is accepted. Once accepted, it is written into the vault and comes back as a normal edge on the next sync.
2. **A note is identified by its `path`.** Everything that points at a note uses `path`. See [Sync and renames](#sync-and-renames).
3. **Two edge layers between notes.**
   - **Connectivity:** one `:LINKS_TO` per (source, target) pair for any body wikilink or embed. Used for degree, PageRank, clusters, orphans, and "is there already a link?".
   - **Semantics:** typed relations (`:BELONG_TO`, `:LEAD_TO`, …) on top of that. A typed relation line also produces the `:LINKS_TO`, so connectivity never depends on whether a link was typed.
4. **Direction follows the writing.** `(belong-to:: [[X]])` written in note A gives `(A)-[:BELONG_TO]->(X)`. Symmetric types (`COMPETE_WITH`, `SIMILAR_TO`, `OPPOSITE_TO`) are stored once, as written, and queried without direction. Reverse edges are never materialized.
5. **Text keys are Unicode NFC, case-folded.** macOS can store filenames as NFD, while links typed in Obsidian are NFC, so `Tham ái` can appear in two byte forms. Normalize to NFC for every lookup key and keep the original string for display.
6. **Edges only connect existing notes.** Links are resolved against a list of every file in the vault. A link to an included note becomes an edge. A link to a note that doesn't exist yet is kept as a key in the source note's `unresolved_targets`, so the most-wanted notes feature still works. Links to files in excluded folders, and to non-note files (images, `.excalidraw`, `.base`), are dropped and counted in the stats report.

## Layers at a glance

| Layer | Nodes | Edges | Built in |
| --- | --- | --- | --- |
| Notes | `:Note` + type label | `:LINKS_TO`, frontmatter edges, `:HAS_CHAPTER` | Phase 2 |
| Semantics | (same) | typed relations | Phase 2 |
| Text | `:Chunk` | `:PART_OF` | Phase 4 |
| Topics | `:Topic` | `:IN_TOPIC`, `:LINKED_TOPIC` | Phase 5 |
| Suggestions | `:Suggestion` | `:FROM`, `:TO` | Phase 4 onward |

## Nodes

### `:Note`
A file in an included folder. Each note carries exactly one second label taken from its folder or tag: `:Evergreen`, `:Literature`, `:Reference`, or `:Artifact`.

#### Labels

| Label | Tag | Folder (fallback) | `subtype` values |
| --- | --- | --- | --- |
| `:Note` | every note | every included folder | |
| `:Evergreen` | `#evergreen/<subtype>` | `Evergreen/` | `concept`, `argument`, `procedure`, `method`, `theory`, `model`, `question` |
| `:Literature` | `#literature/<subtype>` | `Literature/` | `book`, `podcast`, `course`, `article`, `video`, `paper`, `dharma-talk` |
| `:Reference` | `#reference/<subtype>` | `Reference/` | `event`, `people`, `tool`, `company`, `observation`, `fact`, `scripture` |
| `:Artifact` | `#artifact/<subtype>` | `Artifact/` | `project`, `solution`, `writing`, `visual`, `code-snippet`, `trip` |

The tag wins when tag and folder disagree. The `subtype` is the tag part after the `/` and is stored as a property, not a label. The values above come from `00-vault-information.md`; the parser takes whatever the tag says, and the stats report counts notes per subtype so new values show up. Some names are guesses, because the vault spec doesn't give the exact tag: `article`, `video`, `paper`, `dharma-talk`, `code-snippet`. A note with no type tag gets its label from the folder and `subtype = null`.

| Property | Type | Notes |
| --- | --- | --- |
| `path` | string | Vault-relative path, e.g. `Evergreen/Tham ái - Tanha.md`. Unique. Identifies the note. |
| `title` | string | Filename without `.md`, exactly as written |
| `title_key` | string | NFC + case-folded title, used for link resolution |
| `aliases` | list<string> | From frontmatter. Used for search and LLM prompts, not for link resolution. |
| `subtype` | string | `concept`, `argument`, `book`, `event`, `project`, … |
| `tags` | list<string> | Raw tags |
| `role` | string? | `moc`, `book_parent`, `chapter`, or null. MOCs and book parents are excluded from hub and bridge rankings. |
| `is_empty` | bool | True when the kept sections hold no content (title and tags only) |
| `word_count` | int | Of the cleaned body |
| `body_hash` | string | Hash of the cleaned body and tags, title excluded. Drives sync. |
| `mtime` | datetime | File modified time |
| `synced_at` | datetime | Last sync that touched the node |
| `unresolved_targets` | list<string> | Normalized keys of links in this note whose target note doesn't exist yet |

Properties written by algorithms: `pagerank`, `betweenness`, `participation`, `community` (Phase 3 and Phase 5).

### `:Chunk`
A piece of a kept section, used for embeddings and answer citations.

| Property | Type | Notes |
| --- | --- | --- |
| `uid` | string | `<note path>:<order>` |
| `section` | string | `Notes`, `Summary`, `Content`, `Context`, `Learnings`, `MOC`, … |
| `heading_path` | string | e.g. `Summary > Overview` |
| `order` | int | Position within the note |
| `text` | string | Cleaned text. The embedded text is prefixed with `<title> > <heading_path>`. |
| `text_hash` | string | Lets a sync skip re-embedding chunks that didn't change |
| `embedding` | list<float> | 2560 dimensions, Qwen3-Embedding-4B, no instruction prefix |

Chunking: one chunk per kept section. Split sections over about 800 tokens at bullet or paragraph boundaries. Notes with `is_empty = true` get no chunks.

### `:Topic`
A Leiden community with an LLM-written name and summary (Phase 5).

| Property | Type | Notes |
| --- | --- | --- |
| `uid` | string | |
| `name`, `summary` | string | From the LLM |
| `size` | int | Member count |
| `depth_score` | map / props | Statistics for the topic depth score feature |
| `run_id` | string | Leiden run that produced it |

Leiden IDs change between runs. To keep names stable, match each new topic to the previous run's topic with the highest member overlap (Jaccard ≥ 0.5) and reuse its `uid`, `name`, and `summary` unless the membership changed a lot.

### `:Suggestion`
A candidate edge waiting for review. This is the data behind the suggestion review queue.

| Property | Type | Notes |
| --- | --- | --- |
| `uid` | string | |
| `relation` | string | One of the vault vocabulary keys, or `link` for an untyped missing link |
| `method` | string | `vector`, `rule`, `llm` |
| `confidence` | float | 0–1 |
| `evidence_from`, `evidence_to` | string | Quotes from both notes |
| `rule` | string? | e.g. `transitivity`, for `method = rule` |
| `model` | string? | LLM or embedding model name |
| `status` | string | `pending`, `accepted`, `rejected`, `stale` |
| `from_hash`, `to_hash` | string | `body_hash` of both notes at creation. If either changes, the status becomes `stale`. |
| `created_at`, `reviewed_at` | datetime | |

Edges: `(:Suggestion)-[:FROM]->(:Note)` and `(:Suggestion)-[:TO]->(:Note)`. Rejected suggestions are kept, because they tune the confidence threshold and stop the same pair from being suggested again.

## Edges

### From the note body
| Type | From → To | Properties | Source in the note |
| --- | --- | --- | --- |
| `:LINKS_TO` | Note → Note | `count`, `sections` (list) | Any link or embed in kept sections: `[[X]]`, `[[X\|a]]`, `[[X#H]]`, `[[X#^block-id]]`, `![[X]]`, `![[X#Section]]` |
| typed relation | Note → Note | `evidence` (the source line), `source: "user"` | `(rel:: [[X]])` |

Typed relation types map one-to-one from the vault vocabulary by upper-casing and replacing `-` with `_`:

`INSTANCE_OF`, `BELONG_TO`, `CONTRIBUTE_TO`, `SUPPORTS`, `LEAD_TO`, `EXPLAIN_FOR`, `COMPETE_WITH`, `SIMILAR_TO`, `OPPOSITE_TO`, `DEPEND_ON`, `COME_FROM`

Inline keys outside this vocabulary are not turned into edges. They are counted in the stats report, so new relation keys get noticed and added deliberately.

### From frontmatter
| Type | From → To | Field |
| --- | --- | --- |
| `:AUTHORED_BY` | Literature → Reference (people) | `author` |
| `:INVOLVES` | Reference event → Reference (people) | `people` |

Frontmatter edges do not create `:LINKS_TO`. Orphan detection counts them separately, so a Literature note with only an author is not an orphan.

### Structure
| Type | From → To | Properties | Rule |
| --- | --- | --- | --- |
| `:HAS_CHAPTER` | book parent → chapter | `order` (position of the field in the parent note) | Inline field `(has_chapter:: [[chapter_note]])` written in the book parent note. Notes that hold this field get `role = book_parent`, and their targets get `role = chapter`. The wikilink also produces a `:LINKS_TO`, like any other body link. |
| `:PART_OF` | Chunk → Note | | |
| `:IN_TOPIC` | Note → Topic | | Phase 5 |
| `:LINKED_TOPIC` | Topic → Topic | `weight` (edge count between the topics) | Phase 5 topic map |

## Constraints and indexes
```cypher
CREATE CONSTRAINT note_path      IF NOT EXISTS FOR (n:Note)       REQUIRE n.path IS UNIQUE;
CREATE CONSTRAINT chunk_uid      IF NOT EXISTS FOR (c:Chunk)      REQUIRE c.uid IS UNIQUE;
CREATE CONSTRAINT topic_uid      IF NOT EXISTS FOR (t:Topic)      REQUIRE t.uid IS UNIQUE;
CREATE CONSTRAINT suggestion_uid IF NOT EXISTS FOR (s:Suggestion) REQUIRE s.uid IS UNIQUE;

CREATE INDEX note_title_key    IF NOT EXISTS FOR (n:Note)       ON (n.title_key);
CREATE INDEX suggestion_status IF NOT EXISTS FOR (s:Suggestion) ON (s.status);

CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS
FOR (c:Chunk) ON c.embedding
OPTIONS {indexConfig: {`vector.dimensions`: 2560, `vector.similarity_function`: 'cosine'}};

CREATE FULLTEXT INDEX chunk_text IF NOT EXISTS FOR (c:Chunk) ON EACH [c.text];
```

`title_key` is indexed but not unique, because Obsidian allows the same filename in two folders. The loader logs duplicate titles and resolves links to them the way Obsidian does: the shortest path wins.

## GDS projections
| Name | Nodes | Relationships | Used for |
| --- | --- | --- | --- |
| `links_directed` | `:Note` | `:LINKS_TO` (directed, weight = `count`) | PageRank, hub notes |
| `links_undirected` | `:Note` where `role` is not `moc` or `book_parent` | `:LINKS_TO` + typed relations (undirected) | Leiden, betweenness, bridge notes |
| `hierarchy` | `:Note` | `:BELONG_TO`, `:INSTANCE_OF` (directed) | Hierarchy view, cycle detection |

## Example queries

Orphan notes (no body link in or out, no frontmatter edge):
```cypher
MATCH (n:Note)
WHERE n.role IS NULL
  AND NOT (n)-[:LINKS_TO|AUTHORED_BY|INVOLVES]-()
RETURN n.title, labels(n) ORDER BY n.title;
```

Most-wanted notes (unwritten notes ranked by how many notes link to them):
```cypher
MATCH (n:Note)
UNWIND n.unresolved_targets AS target
RETURN target, count(n) AS inbound ORDER BY inbound DESC LIMIT 20;
```

Missing link candidates for one note:
```cypher
MATCH (a:Note {path: $path})<-[:PART_OF]-(c:Chunk)
CALL db.index.vector.queryNodes('chunk_embedding', 20, c.embedding) YIELD node, score
MATCH (node)-[:PART_OF]->(b:Note)
WHERE b <> a AND NOT (a)-[:LINKS_TO]-(b)
  AND NOT EXISTS { (s:Suggestion {status: 'rejected'})-[:FROM]->(a), (s)-[:TO]->(b) }
RETURN b.title, max(score) AS score ORDER BY score DESC LIMIT 10;
```

Transitivity rule (`instance-of` then `belong-to`):
```cypher
MATCH (a:Note)-[:INSTANCE_OF]->(b)-[:BELONG_TO]->(c)
WHERE a <> c AND NOT (a)-[:BELONG_TO]->(c)
RETURN a.title, b.title, c.title;
```

Relationship explanation (shortest typed path):
```cypher
MATCH (x:Note {title_key: $x}), (y:Note {title_key: $y})
MATCH p = shortestPath((x)-[:INSTANCE_OF|BELONG_TO|CONTRIBUTE_TO|SUPPORTS|LEAD_TO|EXPLAIN_FOR|COMPETE_WITH|SIMILAR_TO|OPPOSITE_TO|DEPEND_ON|COME_FROM*..6]-(y))
RETURN [n IN nodes(p) | n.title] AS path, [r IN relationships(p) | type(r)] AS relations;
```

## Sync and renames
Each sync compares the vault files against the `path`, `mtime`, and `body_hash` stored on the `:Note` nodes in Neo4j. There is no separate manifest. Notes are matched by `path`:

| Case | Action |
| --- | --- |
| Unchanged | Skip |
| Modified | Delete the note's outgoing `source: "user"` edges and frontmatter edges, rebuild them from the new parse, re-embed only chunks whose `text_hash` changed, mark affected suggestions `stale` |
| Added | Create the node. Re-resolve the links of every note whose `unresolved_targets` contains the new `title_key`, so those links become edges. |
| Deleted | Delete the node with its chunks. Notes that linked to it get its key added to their `unresolved_targets`. |
| Renamed | Handled as a deleted note plus an added note, because notes are matched by `path`. The renamed note loses its suggestions and `community`, and its chunks are re-embedded. |

If Obsidian's "Automatically update internal links" setting is on, it rewrites links to the new name, so the notes that linked to the renamed note show up as modified and their edges are rebuilt.

## Open questions
- [ ] How is a MOC identified: by the `# MOC` section, a tag, or a naming pattern?
- [ ] Should `Plan-Journal/` daily notes join later as an activity layer, with `material::` and `project::` turned into `:SPENT_TIME_ON {duration}` edges?
