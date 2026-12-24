# GraphRAG features for knowledge management

The features a GraphRAG system can offer over the Obsidian vault, grouped by the job they do. Each feature lists the question it answers and the technique behind it:
- **Graph**: graph algorithms over links and typed relations
- **Vector**: embedding similarity
- **LLM**: reasoning or writing by a language model

# 1. Connect: find relationships not yet written
- **Suggested links**
	- Question: Which notes are about related things but not linked?
	- Technique: Vector similarity + Graph (keep only pairs with no existing link)
- **Typed relation inference**
	- Question: What kind of relation is it: `belong-to`, `lead-to`, `similar-to`, …?
	- Technique: LLM labels each candidate pair with the vault's relation vocabulary, a confidence score, and evidence quotes from both notes
- **Logical inference**
	- Question: What follows from the relations I already wrote?
	- Technique: Graph rules
		- Transitivity: A `instance-of` B and B `belong-to` C → A belongs to C
		- Symmetry: `compete-with`, `similar-to`, `opposite-to` imply the reverse edge
		- Chains: A `lead-to` B and B `lead-to` C → candidate A → C
- **Cross-domain analogies**
	- Question: Where does one domain mirror another (physics ↔ data engineering ↔ Buddhist psychology)?
	- Technique: Vector + LLM, suggesting `similar-to` edges
- **Contradiction finder**
	- Question: Which of my arguments conflict with each other?
	- Technique: LLM over `argument` notes, suggesting `opposite-to` edges or a new `question` note

# 2. Understand: see the shape of the knowledge
- **Topic clusters**
	- Question: What topics does my vault actually contain, regardless of folders and tags?
	- Technique: Graph (Leiden community detection) + LLM names and summarizes each cluster
- **Bridge notes**
	- Question: Which notes connect separate topics?
	- Technique: Graph (betweenness centrality + participation coefficient)
	- Note: every type of note is listed, notes with chapters (Literature `book` and `course` notes) included; a filter by type and subtype narrows the list
- **Hub notes**
	- Question: What are my core ideas?
	- Technique: Graph (PageRank, degree centrality)
- **Hub synthesis**
	- Question: What does the knowledge around this hub say, and how is it organized?
	- Technique: Graph (the notes within 2–3 hops of a hub, with the typed path from each one to the hub) + LLM groups them into themes and writes a structured outline
		- Each theme has a name, a short synthesis, and its notes as wikilinks, each with its role toward the hub (part of, example of, cause, consequence, contrast, source)
		- Every claim cites the notes it comes from; notes the LLM can't place are listed as unplaced, not dropped
	- Note: a multi-hop graph view gets too dense to read once a hub has dozens of neighbours; this outline replaces the picture
- **Topic map**
	- Question: How do my topics relate to each other?
	- Technique: Graph (collapse each cluster to one node, keep the edges between clusters)
	- Note: shown on Topic clusters, above the list of topics, as it is a view of them
- **Compass**
	- Question: How does this note relate to the notes around it?
	- Technique: Graph (a note's edges, each typed relation placed on a side by what it means: above the more general, below the more specific and what follows, left the alike, right the contrasts), on the note page
- **Hierarchy view**
	- Question: Where does this note sit in the trees of `belong-to` / `instance-of` / `contribute-to` relations, and what do those trees look like?
	- Technique: Graph traversal: each tree's size and depth, every path from a note up to each root, the notes below it; flags cycles. A note with several parents is fine: it shows in each tree
- **Relationship explanation**
	- Question: How is X related to Y?
	- Technique: Graph (shortest paths over every edge, typed relations preferred, each step with the line it is written on) + LLM explains the path in words (later)

# 3. Evaluate: where the knowledge is strong or weak
- **Topic depth score**
	- Question: How deep is my knowledge of topic X?
	- Technique: Graph statistics per cluster (note count, share of stubs, typed-relation density, Evergreen vs Literature ratio)
- **Reading gap**
	- Question: What have I read but never turned into my own notes?
	- Technique: Graph (Literature notes with no linked Evergreen notes, and every Literature note with Content); per note, each block of its Content (a top-level bullet or a paragraph) beside the Evergreen notes it links or that are close by chunk vectors: linked, similar, new, or too short to match
- **Most-wanted notes**
	- Question: Which unwritten notes do many of my notes link to?
	- Technique: Graph (`unresolved_targets` ranked by how many notes link to them)
- **Orphan notes**
	- Question: Which notes are isolated?
	- Technique: Graph (degree 0–1)
- **Open questions**
	- Question: Which `question` notes have no answers yet?
	- Technique: Graph (question notes with no linked argument or theory notes)
- **Knowledge gaps between topics**
	- Question: Which related topics are disconnected in my notes?
	- Technique: Vector + Graph (clusters close in meaning but with few edges between them)
- **Self-quiz**
	- Question: Do I actually know this, or did I only write it down?
	- Technique: LLM generates questions from a cluster and grades my answers against my own notes

# 4. Recall: ask questions about the notes
- **Local Q&A**
	- Question: What do my notes say about X?
	- Technique: Vector hit → expand to graph neighbors → rerank → answer with wikilink citations
- **Global Q&A**
	- Question: Summarize everything I know about Y.
	- Technique: Community summaries combined by an LLM (map-reduce)
- **Position summary**
	- Question: What do I think about X, for and against?
	- Technique: Graph (argument notes linked to X) + LLM
- **Timeline Q&A**
	- Question: What happened in year N, and who was involved?
	- Technique: Graph (Reference event notes with `date`, `change_type`, `scale`, `people`)

# 5. Act: turn the findings into next steps
- **Suggestion review queue**
	- An Obsidian Base listing suggested relations with confidence and evidence
	- Accepting one writes `(relation:: [[X]])` into the note
	- Rejections are kept to tune the confidence threshold
- **Weekly knowledge report**
	- A generated note with new clusters, top gaps, stubs to write, and bridge opportunities
- **Next-action list**
	- Examples: "Write note X (7 notes link to it)", "Add `belong-to` to these 12 orphans", "Review 3 `opposite-to` tensions"
- **Bridge note drafts**
	- LLM drafts a new note that connects two clusters
- **MCP tools**
	- Built (`vaultgraph mcp`, read-only): `overview`, `note_compass`, `note_tree`, `explain_path`, `semantic_search`, `extraction_coverage`, `hub_notes`, `orphans`, `topics`, `note_topic`, `bridge_notes`; callable from Claude or Kiro next to `mcp-obsidian`, which reads the notes. Lists of work (most-wanted, reading gap, open questions, suggested links, inferred relations) stay in the web app
	- Later: `ask`
