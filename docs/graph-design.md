# Graph design (Neo4j)

The Neo4j schema for the vault graph. It follows `vault-information.md` (what the vault contains) and `project-plan.md` (when each part gets built).

## Three-graph architecture
The database holds three graphs with different levels of trust. Each graph has its own nodes and edges, and they meet only through a few bridge edges.

| Graph | Holds | Trust | Nodes | Edges inside | Status |
| --- | --- | --- | --- | --- | --- |
| **Domain graph** | Notes and the relationships written in them | Curated: the vault is the source of truth | `:Evergreen`, `:Literature`, `:Reference`, `:Artifact` (each also `:Note`) | `:LINKS_TO`, typed relations, frontmatter edges | Built |
| **Lexical graph** | The text of each note, split into chunks | Derived deterministically from the text | `:Chunk`, some also `:Block` (the `:Note` is the document) | `:PART_OF` | Built |
| **Subject graph** | Entities extracted from the chunks, and their links to notes | Inferred by an LLM and entity resolution | `:Entity` | `:RELATES_TO` | Not scheduled yet |

How the graphs connect:

```
Domain graph        (:Note)-[:BELONG_TO|LINKS_TO|…]->(:Note)
                       ▲                         ▲
                   :PART_OF                  :RESOLVES_TO
                       │                         │
Lexical graph       (:Chunk) ──:MENTIONS──▶ (:Entity)        Subject graph
```

- **Lexical → Domain:** `(:Chunk)-[:PART_OF]->(:Note)`. A note is both a curated entity and a document, so the `:Note` node is also the document node of the lexical graph. There is no separate `:Document` node.
- **Lexical → Subject:** `(:Chunk)-[:MENTIONS]->(:Entity)`, written by entity extraction.
- **Subject → Domain:** `(:Entity)-[:RESOLVES_TO]->(:Note)`, written by entity resolution.

Outside the three graphs sits one kind of derived data: `:Suggestion` (candidate domain edges waiting for review, not built yet). Analytics are computed on read and not stored: hub notes (PageRank), missing links, and topics (Leiden). See [Derived data](#derived-data).

## Design rules
1. **The vault is the source of truth for the domain graph.** Every note-to-note edge in the domain graph comes from something written in a note. Machine output (vector, rule, entity, or LLM suggestions) lives in `:Suggestion` nodes until it is accepted. Once accepted, it is written into the vault and comes back as a normal domain edge on the next sync.
2. **Inferred data never becomes domain data directly.** The subject graph can point at notes through `:RESOLVES_TO`, but it never creates note-to-note edges. Anything it implies about notes goes through `:Suggestion`.
3. **A note is identified by its `path`.** Everything that points at a note uses `path`.
4. **Two edge layers between notes** (domain graph).
   - **Connectivity:** one `:LINKS_TO` per (source, target) pair for every link in the note: body wikilinks and embeds, and links in frontmatter edge fields (`author`, `people`). Used for degree, PageRank, clusters, orphans, and "is there already a link?".
   - **Semantics:** typed relations and frontmatter edges (`:BELONG_TO`, `:AUTHORED_BY`, …) on top of that. Each also produces the `:LINKS_TO`, so connectivity never depends on whether a link was typed or where it was written.
5. **Direction follows the writing.** `(belong-to:: [[X]])` written in note A gives `(A)-[:BELONG_TO]->(X)`. Symmetric types (`COMPETE_WITH`, `SIMILAR_TO`, `OPPOSITE_TO`) are stored once, as written, and queried without direction. Reverse edges are never materialized.
6. **Text keys are Unicode NFC, case-folded.** macOS can store filenames as NFD, while links typed in Obsidian are NFC, so `Tham ái` can appear in two byte forms. Normalize to NFC for every lookup key (`title_key`, `name_key`) and keep the original string for display.
7. **Edges only connect existing notes.** Links are resolved against a list of every file in the vault. A link to an included note becomes an edge. A link to a note that doesn't exist yet is kept as a key in the source note's `unresolved_targets`, so the most-wanted notes feature still works. Links to files in excluded folders, and to non-note files (images, `.excalidraw`, `.base`), are dropped and counted in the stats report.

## Domain graph
Curated notes and the relationships the user wrote. Everything here can be traced to a line in the vault.

### Note entities
The domain graph has four note entities: **Evergreen**, **Literature**, **Reference**, and **Artifact**. Each one has its own properties on top of a shared base.

Every note node carries two labels: its entity label and `:Note`. The entity label holds the properties specific to that entity. The shared `:Note` label exists for things that work the same way across all four:
- **Identity:** one `path` uniqueness constraint and one `title_key` index across the whole vault, because a wikilink can point at any entity.
- **Edges:** `:LINKS_TO` and typed relations connect notes of any entity, e.g. an Evergreen note can `COME_FROM` a Literature note.
- **Graph-wide algorithms:** GDS projections, orphan and most-wanted queries, and `:PART_OF` from chunks.

| Entity | Label | Tag | Folder (fallback) | `subtype` values | Kept sections |
| --- | --- | --- | --- | --- | --- |
| Evergreen | `:Evergreen` | `#evergreen/<subtype>` | `Evergreen/` | `concept`, `argument`, `procedure`, `method`, `theory`, `model`, `question` | `# Notes` |
| Literature | `:Literature` | `#literature/<subtype>` | `Literature/` | `book`, `podcast`, `course`, `article`, `video`, `paper`, `dharma-talk` | `# Summary`, `# Content` |
| Reference | `:Reference` | `#reference/<subtype>` | `Reference/` | `event`, `people`, `tool`, `company`, `observation`, `fact`, `scripture` | `# Note` / `# Notes` |
| Artifact | `:Artifact` | `#artifact/<subtype>` | `Artifact/` | `project`, `solution`, `writing`, `visual`, `code-snippet`, `trip` | `# Context`, `# Learnings` |

The tag wins when tag and folder disagree. The `subtype` is the tag part after the `/` and is stored as a property, not a label. The values above come from `vault-information.md`; the parser takes whatever the tag says, and the stats report counts notes per subtype so new values show up. Some names are guesses, because `vault-information.md` doesn't give the exact tag: `article`, `video`, `paper`, `dharma-talk`, `code-snippet`. A note with no type tag gets its entity from the folder and `subtype = null`.

Frontmatter fields not listed for an entity are ignored, and counted per entity in the stats report so new fields get noticed and added deliberately. The same goes for a field whose "Applies to" column names other subtypes, e.g. `date` on a Reference `tool` note. A note with no subtype reads every field of its entity, since there is nothing to check against. An Evergreen note with no subtype is reported as a parse error.

#### Shared properties (`:Note`)
Every note has these, whatever its entity.

| Property | Type | Notes |
| --- | --- | --- |
| `path` | string | Vault-relative path, e.g. `Evergreen/Tham ái - Tanha.md`. Unique. Identifies the note. |
| `title` | string | Filename without `.md`, exactly as written |
| `title_key` | string | NFC + case-folded title, used for link resolution and entity resolution |
| `aliases` | list<string> | From frontmatter. Used for search, entity resolution, and LLM prompts, not for link resolution. |
| `subtype` | string? | From the tag, see the table above |
| `tags` | list<string> | Raw tags |
| `is_empty` | bool | True when the kept sections hold no content (title and tags only) |
| `word_count` | int | Of the cleaned body |
| `body_hash` | string | Hash of the cleaned body, tags, and frontmatter, title excluded. Drives sync. |
| `mtime` | datetime | File modified time |
| `synced_at` | datetime | Last sync that touched the node |
| `unresolved_targets` | list<string> | Normalized keys of links in this note whose target note doesn't exist yet |

No algorithm writes properties to notes: PageRank, betweenness, participation, and communities are streamed from a temporary GDS graph when they are read.

#### `:Evergreen`
A timeless, reusable idea, typed by what kind of idea it is.

| Property | Type | Applies to | Notes |
| --- | --- | --- | --- |
| `subtype` | string | all | Required in practice: the subtype is the main thing an Evergreen note says about itself |

Evergreen notes have no entity-specific frontmatter yet. Their structure lives in the body: typed relations make up most of the domain graph's semantic edges, and the subtype tells the LLM features what shape the note should have (a `concept` has a genus and differentia, an `argument` has a conclusion and premises).

#### `:Literature`
Notes on a source: a book, article, video, paper, course, podcast, or dharma talk.

| Property | Type | Applies to | Notes |
| --- | --- | --- | --- |
| `source_title` | string? | all | Frontmatter `title`: the source's own title, which can differ from the note's filename |
| `source_url` | string? | all | Frontmatter `source` |
| `published_year` | int? | all | Frontmatter `published_year` |
| `status` | string? | all | Frontmatter `status`, e.g. `captured`, `archived` |

Edges: `:AUTHORED_BY` to Reference `people` notes (frontmatter `author`), and a plain `:LINKS_TO` from a note with chapters (a book, a course, …) to each chapter, listed in its `# Content`. Author names that point at notes that don't exist yet go to `unresolved_targets`, like any other link.

#### `:Reference`
A particular thing: an event, person, tool, company, observation, fact, or scripture.

| Property | Type | Applies to | Notes |
| --- | --- | --- | --- |
| `date` | string? | `event` | Frontmatter `date`, ISO format. Can be partial, e.g. `2019-06`, so it is stored as a string. |
| `change_type` | string? | `event` | `gain`, `loss`, `crisis`, `milestone`, `discovery` |
| `scale` | string? | `event` | `major`, `moderate`, `minor` |
| `years` | list<int> | `event` | Frontmatter `years`. Written as wikilinks; the year is read from the link text and the link itself is not an edge. |
| `occupation` | list<string> | `people` | Frontmatter `occupation`, a list or one value, as written, e.g. `philosopher` |
| `year_of_birth` | int? | `people` | Frontmatter `year_of_birth`, plain (`1844`) or a year wikilink (`[[1844]]`); negative for BCE (`-600`) |
| `year_of_death` | int? | `people` | Frontmatter `year_of_death`, read the same way |

Edges: `:INVOLVES` from an `event` to Reference `people` notes (frontmatter `people`). Reference notes are the usual targets of `:AUTHORED_BY` and `:INVOLVES`.

#### `:Artifact`
A synthesized output: a project, solution, piece of writing, visual, code snippet, or trip.

| Property | Type | Applies to | Notes |
| --- | --- | --- | --- |
| `active` | bool? | `project` | Frontmatter `active` |
| `years` | list<int> | `project` | Frontmatter `years`, read the same way as on Reference events |

### Edges from the note body
| Type | From → To | Properties | Source in the note |
| --- | --- | --- | --- |
| `:LINKS_TO` | Note → Note | `count`, `sections` (list; `frontmatter: <field>` for a frontmatter link) | Any link or embed in kept sections: `[[X]]`, `[[X\|a]]`, `[[X#H]]`, `[[X#^block-id]]`, `![[X]]`, `![[X#Section]]`, and any link in a frontmatter edge field |
| typed relation | Note → Note | `evidence` (the source line), `source: "user"` | `(rel:: [[X]])` |

Typed relation types map one-to-one from the vault vocabulary by upper-casing and replacing `-` with `_`:

`INSTANCE_OF`, `BELONG_TO`, `CONTRIBUTE_TO`, `SUPPORT`, `LEAD_TO`, `EXPLAIN_FOR`, `COMPETE_WITH`, `SIMILAR_TO`, `OPPOSITE_TO`, `DEPEND_ON`, `COME_FROM`, `RAISE_QUESTION`, `ANALOGOUS_TO`

Books and courses link to their chapters with plain links, so there is no chapter relation. PageRank ranks a note by the links into it, so a book that links to every chapter doesn't rise among the hub notes. Betweenness has no direction, so those links do raise a book's score; bridge notes still include books and courses, as leaving them out would hide links between topics that were written on purpose, and few of them rank high.

Each vocabulary relation also has an entry in `relations.compass`, which places it around a note on the note page and in the `note_compass` tool (its side, its name read from each end, its hint); the settings don't load if the two lists differ.

Inline keys outside this vocabulary are not turned into edges. They are counted in the stats report, so new relation keys get noticed and added deliberately.

### Edges from frontmatter
| Type | From → To | Field |
| --- | --- | --- |
| `:AUTHORED_BY` | Literature → any note, usually a Reference `people` note | `author` |
| `:INVOLVES` | Reference event → any note, usually a Reference `people` note | `people` |

The target's entity is not checked: an author can be a company, a tool, or another note.

These are configured in `relations.frontmatter_edges` in `config.yaml`: the entity, the field, the relationship type, and optionally the subtypes the field applies to. Adding an entry adds an edge type without code changes. A type can't reuse `LINKS_TO` or a vocabulary type.

A frontmatter link also creates a `:LINKS_TO`, like a body link. So a Literature note with only an author is linked, not an orphan, and authors and people count toward degree, PageRank, and clusters.

## Lexical graph
The unstructured text of the vault. Documents are the `:Note` nodes; the text lives in `:Chunk` nodes attached to them.

### `:Chunk`
A piece of a kept section, used for embeddings, entity extraction, and answer citations.

| Property | Type | Notes |
| --- | --- | --- |
| `uid` | string | `<note path>:<order>` |
| `section` | string | `Notes`, `Summary`, `Content`, `Context`, `Learnings`, … |
| `heading_path` | string | e.g. `Summary > Overview` |
| `order` | int | Position within the note |
| `text` | string | Cleaned text. The embedded text is prefixed with `<title> > <heading_path>`. |
| `text_hash` | string | SHA-256 of the embedded text. Lets `embed` reuse vectors of chunks that didn't change |
| `text_plain` | string | `text` lower-cased and without accents (`text.plain()`), for the Words search: "ca phe" finds "cà phê". `embed` fills it on chunks written before it existed |
| `tokens` | int | Token count of the embedded text |
| `embedding` | list<float> | 1024 dimensions, Qwen3-Embedding-0.6B, no instruction prefix |
| `model` | string | Model id, e.g. `local:Qwen3-Embedding-0.6B`. Vectors of different models never share the index. |
| `embedded_at` | datetime | |

On `:Note`, `chunked_hash` is the `body_hash` the note's chunks were built from, and `chunked_with` a hash of the chunking rules' version and the settings that move chunk boundaries (`chunking` in `config.yaml`). `embed` chunks a note again when either differs, so changing the rules or the settings re-chunks every note on the next normal `embed`; chunks whose text didn't change keep their vectors through `text_hash`.

Chunking: one chunk per top-level kept section, subheadings included. Sections over 800 tokens split between subheadings first, then at blank lines and top-level bullets, then at words. Notes with `is_empty = true` get no chunks.

The sections listed in `chunking.split_by_block` (`Literature.Content`) are cut differently: one chunk per **block**, a top-level bullet with its nested lines or a paragraph outside a bullet, in the order written. A block over 800 tokens splits as above, its parts sharing one `block` number.

### `:Block`
A `:Chunk` from a `split_by_block` section: one idea as written. It has every `:Chunk` property, is in the `chunk_embedding` index like any chunk, and adds:

| Property | Type | Notes |
| --- | --- | --- |
| `block` | int | The block's index in the note, from 0. The parts of a split block share it. |
| `text_tokens` | int | Token count of `text`, without the `<title> > <heading_path>` prefix that `tokens` includes. Blocks under `blocks.min_tokens` aren't matched. |
| `link_keys` | list<string> | The `title_key` of each link anywhere in the block (a bullet's nested lines included), in order. A block is linked to a note when one matches its `title_key`. |

Each block of a `blocks.from` note (Literature) is matched, when read, against the notes of the `blocks.to` entities (Evergreen): see [Lexical graph](#lexical-graph-1) under Queries.

### Edges
| Type | From → To | Properties | Rule |
| --- | --- | --- | --- |
| `:PART_OF` | Chunk → Note | | Bridge to the domain graph. Every chunk has exactly one. |

## Subject graph
Entities an LLM extracts from the chunks: people, concepts, places, works, tools, and so on, whether or not the vault has a note for them. Entity resolution then links each entity to the domain note it refers to, when there is one.

### `:Entity`
| Property | Type | Notes |
| --- | --- | --- |
| `uid` | string | `<type>:<name_key>`. Unique. |
| `name` | string | Most common surface form, as written |
| `name_key` | string | NFC + case-folded name |
| `type` | string | `person`, `concept`, `place`, `organization`, `work`, `tool`, `event`, … The extraction prompt fixes the list. |
| `description` | string | Short LLM description, merged across mentions |
| `aliases` | list<string> | Other surface forms seen in the chunks (e.g. Vietnamese and English names) |
| `embedding` | list<float> | Embedding of `name: description`, same model and dimensions as `:Chunk`. Used for resolution. |
| `model` | string | Extraction model |
| `extracted_at` | datetime | |

Entities are merged on `uid` during extraction, so the same name and type mentioned in many chunks is one node.

### Edges
| Type | From → To | Properties | Rule |
| --- | --- | --- | --- |
| `:MENTIONS` | Chunk → Entity | `surface` (text as written) | Bridge from the lexical graph. One per (chunk, entity). |
| `:RELATES_TO` | Entity → Entity | `relation`, `evidence`, `chunk_uid`, `confidence` | Relationship stated in a chunk. `relation` uses the vault vocabulary keys when one fits, otherwise free text. |
| `:RESOLVES_TO` | Entity → Note | `method`, `confidence`, `resolved_at` | Bridge to the domain graph, written by entity resolution. At most one per entity. |

### Entity resolution
Each entity is matched to a note in this order. The first step that matches wins.

| Step | `method` | Rule | `confidence` |
| --- | --- | --- | --- |
| 1 | `title` | `name_key` or an alias equals a note's `title_key` | 1.0 |
| 2 | `alias` | `name_key` or an alias equals a note's frontmatter alias (normalized) | 0.95 |
| 3 | `semantic` | Entity `embedding` vs. chunk embeddings, aggregated per note; the top candidates go to an LLM judge with the entity description and the note's first chunk | LLM score |

`:RESOLVES_TO` is written only above a confidence threshold, set from a hand-labelled sample. Entities with no match stay unresolved. An unresolved entity mentioned in many notes is a candidate for a new note, alongside the most-wanted notes from `unresolved_targets`.

The subject graph never adds note-to-note edges (design rule 2). When the subject graph connects two unlinked notes, for example a chunk of note A mentions an entity resolved to note B, or a `:RELATES_TO` joins entities resolved to A and B, the pair becomes a `:Suggestion` with `method = entity`.

## Derived data
Review data computed from the three graphs. Not part of any of them.

Topics are not stored. Like hub notes, Leiden streams its communities from a temporary GDS graph (`links_undirected`) when the topics are read; the API caches them until a sync changes the graph.

- **A pair of linked notes counts once,** however many edges join it. A typed relation is stored with a `LINKS_TO` beside it; the typed one decides the weight (`topics.typed_weight`, 3), and any other pair weighs 1, `author` and `people` links included.
- **The pairs are projected sorted,** and Leiden runs with a fixed seed on one thread: the order of the pairs changes what it finds, so without this each run would give other topics.
- **A group below `topics.min_size` notes** is counted, not listed. Most are notes linked to each other and to nothing else.
- **Topics have layers,** one per entry of `topics.layers`. The first groups the whole graph; each next one runs Leiden again inside each topic with more than `split_above` notes, on its notes and the links between them only, so a subtopic is always inside its topic. (The whole graph at a higher gamma gives topics that cross those of a lower one.) A topic that gives fewer than two subtopics stays whole, and notes in smaller groups are in no subtopic.
- **A topic has no id that outlives a sync.** It is addressed by any note in it; its `key` is the note it is named after. LLM-written names come later.
- **A topic or subtopic is named after its broadest note:** the Evergreen or Reference note with the most of its notes below it, following `relations.hierarchy` from child to parent over any number of steps (through notes outside the topic too, which are not counted). That needs at least `topics.name_share` (30%) of all its notes, because a note above only a few says nothing about the rest. Otherwise it is named after its most linked Evergreen or Reference note, else its most linked note. The most linked of equally broad notes wins.

### `:Suggestion`
A candidate domain edge waiting for review. This is the data behind the suggestion review queue.

| Property | Type | Notes |
| --- | --- | --- |
| `uid` | string | |
| `relation` | string | One of the vault vocabulary keys, or `link` for an untyped missing link |
| `method` | string | `vector`, `rule`, `entity`, `llm` |
| `confidence` | float | 0–1 |
| `evidence_from`, `evidence_to` | string | Quotes from both notes |
| `rule` | string? | e.g. `transitivity`, for `method = rule` |
| `model` | string? | LLM or embedding model name |
| `status` | string | `pending`, `accepted`, `rejected`, `stale` |
| `from_hash`, `to_hash` | string | `body_hash` of both notes at creation. If either changes, the status becomes `stale`. |
| `created_at`, `reviewed_at` | datetime | |

Edges: `(:Suggestion)-[:FROM]->(:Note)` and `(:Suggestion)-[:TO]->(:Note)`. Rejected suggestions are kept, because they tune the confidence threshold and stop the same pair from being suggested again.

## Constraints and indexes
The full set, by graph. Each part is created only when the feature that needs it is built; in particular a vector index is not created ahead of time, because its dimension can't be changed later. `chunk_embedding` is created by `vaultgraph embed` with `embedding.dimensions` from `config.yaml`; the rest are in `queries/schema.cypher`.

```cypher
// Domain graph
CREATE CONSTRAINT note_path      IF NOT EXISTS FOR (n:Note)       REQUIRE n.path IS UNIQUE;
CREATE INDEX note_title_key      IF NOT EXISTS FOR (n:Note)       ON (n.title_key);

// Lexical graph
CREATE CONSTRAINT chunk_uid      IF NOT EXISTS FOR (c:Chunk)      REQUIRE c.uid IS UNIQUE;
CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS
FOR (c:Chunk) ON c.embedding
OPTIONS {indexConfig: {`vector.dimensions`: 1024, `vector.similarity_function`: 'cosine'}};
// Over the accent-free text. Accents are removed in Python, not by Neo4j's
// standard-folding analyzer, which also drops English stop words and so would drop
// Vietnamese syllables such as "bút" or "ít" once their accents are gone.
CREATE FULLTEXT INDEX chunk_plain IF NOT EXISTS FOR (c:Chunk) ON EACH [c.text_plain]
  OPTIONS {indexConfig: {`fulltext.analyzer`: 'standard-no-stop-words'}};

// Subject graph
CREATE CONSTRAINT entity_uid     IF NOT EXISTS FOR (e:Entity)     REQUIRE e.uid IS UNIQUE;
CREATE INDEX entity_name_key     IF NOT EXISTS FOR (e:Entity)     ON (e.name_key);
CREATE VECTOR INDEX entity_embedding IF NOT EXISTS
FOR (e:Entity) ON e.embedding
OPTIONS {indexConfig: {`vector.dimensions`: 1024, `vector.similarity_function`: 'cosine'}};

// Derived data
CREATE CONSTRAINT suggestion_uid IF NOT EXISTS FOR (s:Suggestion) REQUIRE s.uid IS UNIQUE;
CREATE INDEX suggestion_status   IF NOT EXISTS FOR (s:Suggestion) ON (s.status);
```

`title_key` is indexed but not unique, because Obsidian allows the same filename in two folders. The loader logs duplicate titles and resolves links to them the way Obsidian does: the shortest path wins.

## GDS projections
All projections read the domain graph only. Subject graph edges are inferred and would skew centrality and communities.

| Name | Nodes | Relationships | Used for |
| --- | --- | --- | --- |
| `links_directed` | `:Note` | `:LINKS_TO` (directed, weight = `count`) | PageRank, hub notes |
| `links_undirected` | `:Note` with a link | Each linked pair once, undirected, over `:LINKS_TO`, typed relations, and frontmatter edges; weight = `topics.typed_weight` for a typed relation, else 1 (betweenness ignores the weight: GDS would read it as a distance) | Leiden, betweenness, bridge notes |
| `hierarchy` | `:Note` | The relations in `relations.hierarchy`: `:BELONG_TO`, `:INSTANCE_OF`, `:CONTRIBUTE_TO` (directed, child to parent) | Hierarchy view, cycle detection |

## Example queries

### Domain graph
Orphan notes (no edge to or from another note, including frontmatter edges):
```cypher
MATCH (n:Note)
WHERE NOT (n)--(:Note)
RETURN n.title, labels(n) ORDER BY n.title;
```

Most-wanted notes (unwritten notes ranked by how many notes link to them):
```cypher
MATCH (n:Note)
UNWIND n.unresolved_targets AS target
RETURN target, count(n) AS inbound ORDER BY inbound DESC LIMIT 20;
```

Transitivity rule (`instance-of` then `belong-to`):
```cypher
MATCH (a:Note)-[:INSTANCE_OF]->(b)-[:BELONG_TO]->(c)
WHERE a <> c AND NOT (a)-[:BELONG_TO]->(c)
RETURN a.title, b.title, c.title;
```

Relationship explanation (`queries/relationship/shortest.cypher`): the shortest paths over every note-to-note edge, in either direction, as distinct chains of notes. `$types` is `LINKS_TO`, the vocabulary types, and the frontmatter edge types. Typed relations alone almost never join two notes (none of 200 random pairs of non-empty notes within 6 steps on the real vault), so plain links count too, and `features/relationship.py` puts paths with more typed steps first; `typed.cypher` looks for a typed-only path beside them. The bound, 12, is `paths.search_hops`, which Cypher can't take as a parameter.
```cypher
MATCH (a:Note {path: $a}), (b:Note {path: $b})
MATCH p = allShortestPaths((a)-[*..12]-(b))
WHERE all(r IN relationships(p) WHERE type(r) IN $types)
WITH DISTINCT [n IN nodes(p) | n.path] AS chain
RETURN chain
LIMIT $limit;
```

### Lexical graph
Similar notes of one note (`queries/missing_links/similar_notes.cypher`): the best chunk pair per note, linked or not. A missing link is a pair with no edge of any type either way; `all_pairs.cypher` runs the same call for every chunk. Once the review queue is built, rejected `:Suggestion` pairs are left out too.
```cypher
MATCH (a:Note {path: $path})<-[:PART_OF]-(c:Chunk)
CALL db.index.vector.queryNodes('chunk_embedding', $k, c.embedding) YIELD node, score
MATCH (node)-[:PART_OF]->(b:Note)
WHERE b <> a
WITH a, b, score, c, node ORDER BY score DESC
WITH a, b, collect({score: score, from: c, to: node})[0] AS best
RETURN b.path AS path, best.score AS score, EXISTS { (a)--(b) } AS linked
ORDER BY score DESC LIMIT $limit;
```

Blocks of one note (`queries/reading_gap/nearest.cypher`, `linked.cypher`): for each `:Block`, the nearest chunks of the `blocks.to` notes, best chunk per note. The vector index only finds the candidates: it quantizes vectors, so its scores are approximate, and each candidate is scored again exactly with `vector.similarity.cosine`, the same function that scores the notes the block links.
```cypher
MATCH (c:Block)-[:PART_OF]->(n:Note {path: $path})
CALL db.index.vector.queryNodes('chunk_embedding', $neighbours, c.embedding) YIELD node
MATCH (node)-[:PART_OF]->(t:Note)
WHERE t <> n AND any(l IN labels(t) WHERE l IN $to)
WITH c, t, node, vector.similarity.cosine(c.embedding, node.embedding) AS score
ORDER BY score DESC
WITH c, t, collect({score: score, chunk: node})[0] AS best
RETURN c.block AS block, t.path AS path, best.score AS score;
```

### Subject graph
Notes that mention a note's subject without linking to it:
```cypher
MATCH (target:Note {path: $path})<-[:RESOLVES_TO]-(e:Entity)<-[:MENTIONS]-(:Chunk)-[:PART_OF]->(src:Note)
WHERE src <> target AND NOT (src)-[:LINKS_TO]-(target)
RETURN src.title, count(*) AS mentions ORDER BY mentions DESC;
```

Candidate new notes (unresolved entities mentioned across many notes):
```cypher
MATCH (e:Entity)<-[:MENTIONS]-(:Chunk)-[:PART_OF]->(n:Note)
WHERE NOT (e)-[:RESOLVES_TO]->()
RETURN e.name, e.type, count(DISTINCT n) AS notes ORDER BY notes DESC LIMIT 20;
```

## Sync and renames
Each sync compares the vault files against the `path`, `mtime`, and `body_hash` stored on the `:Note` nodes in Neo4j. There is no separate manifest. Notes are matched by `path`. Each graph updates in turn: domain, then lexical, then subject.

| Case | Domain graph | Lexical graph | Subject graph |
| --- | --- | --- | --- |
| Unchanged | Skip | Skip | Skip |
| Modified | Delete all the note's outgoing note-to-note edges, rebuild them from the new parse, mark affected suggestions `stale` | Re-embed only chunks whose `text_hash` changed; delete chunks that no longer exist | Re-extract only changed chunks, replacing their `:MENTIONS` and `:RELATES_TO` edges |
| Added | Create the node. Re-resolve the links of every note whose `unresolved_targets` contains the new `title_key`, so those links become edges. | Chunk and embed the note | Extract its chunks. Re-run resolution for unresolved entities, since the new note may match them. |
| Deleted | Delete the node. Notes that linked to it get its key added to their `unresolved_targets`. | Delete its chunks | Delete its chunks' `:MENTIONS` and `:RELATES_TO`. Entities that resolved to it become unresolved. |
| Renamed | Handled as a deleted note plus an added note, because notes are matched by `path`. The renamed note loses its suggestions. | Re-embedded, as an added note | Re-extracted, as an added note; its entities are resolved again |

After every sync, entities with no remaining `:MENTIONS` are deleted.

If Obsidian's "Automatically update internal links" setting is on, it rewrites links to the new name, so the notes that linked to the renamed note show up as modified and their edges are rebuilt.
