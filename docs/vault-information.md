
## Vault layout

| Folder | Content | Approx. notes | Include? |
| --- | --- | --- | --- |
| `Evergreen/` | Timeless, reusable ideas (typed by tag) | ~460 | Yes — start here |
| `Literature/` | Notes on books, articles, videos, papers, courses, podcasts, dharma talks | ~550 | Yes |
| `Reference/` | Particular things: events, people, tools, companies, scriptures | ~135 | Yes |
| `Artifact/` | Synthesized outputs: projects, solutions, writing, trips, code snippets | ~70 | Yes |
| `Plan-Journal/` | Daily notes `Daily/YYYY-MM-DD.md`, weekly notes | many | No (phase 1) |
| `Structure/` | Dashboards, `.base` configs | — | No |
| `Utilities/` | Templates, DataCore JSX, QuickAdd scripts, attachments, Excalidraw, clipper | — | No |
| `.idea/` | Temp working copies | — | No |

Also exclude `*.excalidraw.md` files (drawing JSON) and `Reference/Template - Reference Note.md`.

## Note taxonomy (node types)

Type comes from the **tag**, falling back to the **folder**.

**Evergreen** (`#evergreen/<subtype>`):

- `concept` — what it is/means; defined genus–differentia style (broader category + differentiating traits). Analogies/metaphors are also classed as concepts.
- `argument` — reasons supporting/challenging a claim; title = conclusion; body = premises + reasoning. (Considering `evergreen/argument/principle`.)
- `procedure` — sequential how-to steps (may be renamed "technique").
- `method` — an overall approach/strategy to a problem.
- `theory` — why X happens; cause–effect; hypothesis or scientific theory.
- `model` — how something works/is structured; physical or conceptual model; can contain concepts.
- `question` — big open question acting as a hub.

**Literature** (`#literature/<kind>`): `book`, `podcast`, `course`, plus articles/videos/papers. Books are split into a parent note plus chapter notes named `<Book> - <Author> - Chapter N <Title>`; the parent's `# Content` lists chapter wikilinks.

**Reference** (`#reference/<kind>`): `event`, `people`, `tool`, also company, observation, fact, scripture. Events have frontmatter `date`, `change_type` (gain/loss/crisis/milestone/discovery), `scale` (major/moderate/minor), `people`, `years`.

**Artifact** (`#artifact/<kind>`): `project` (frontmatter `years`, `active`), solution, writing, visual, code snippet, trip.

## Note file anatomy

Common frontmatter: `aliases`, `tags`. Literature adds `title`, `source` (URL), `author` (wikilinks to people), `published_year`, sometimes `status` (e.g. `captured`, `archived`).

Typical evergreen body:

```
---
aliases: [craving, Tanha]
tags: [evergreen/concept]
---
Created: `= dateformat(this.file.ctime, "yyyy-MM-dd HH:mm")`
Updated: `= dateformat(this.file.mtime, "yyyy-MM-dd HH:mm")`
# Notes
...real content, bullet lists with wikilinks...
- This belongs to (belong-to:: [[Data Engineering Lifecycle]])
# Activities
## Time Dashboard
```datacorejsx ... ```
## Developing notes
- [x] Some task #task/note [area:: Mind] [effort:: background]
```

Section conventions by type:

- Evergreen: `# Notes` (content) → `# Activities` (dashboards + tasks).
- Literature: `# Summary` → `## Overview` (TL;DR), `## Analytics`, `## Evaluation`; then `# Content`; then `# Activities` (`## Time Dashboard`, `## Consuming resources`).
- Reference: `# Note` or `# Notes`.
- Artifact project: `# Context`, `# Learnings`, `# Activities`, `# Dashboard`.

## Parsing rules

**Keep:** frontmatter, `# Notes` / `# Note` / `# Summary` / `# Content` / `# Context` / `# Learnings` sections.

**Strip before embedding/extraction:**

- the `# Activities` and `# Dashboard` sections
- fenced `datacorejsx` / `dataview` blocks
- inline queries ``= ...`` (the Created/Updated lines)
- Templater blocks `<%* ... %>`
- task checkboxes and inline task fields such as `[area:: X]` and `[effort:: Y]` (keep `area` as a note property if wanted)
- block IDs `^abc123`

**Links to handle:**

- `[[Target]]`, `[[Target|alias text]]`, `[[Target#Heading]]`, `[[Note#^blockid|text]]`
- embeds `![[Note#Section|no-heading]]`
- frontmatter links in `author` and `people` become edges (configured in `relations.frontmatter_edges`); `years` is read as a property; other fields, such as `parents`, are reported as unknown
- resolve targets by filename, not by `aliases`, matching Obsidian
- many wikilinks point to **notes that don't exist yet** (especially in "concepts to research later" lists) → kept in the source note's `unresolved_targets`, not as nodes

**Robustness:** some notes have stray text before `Created:`; empty template sections are common; many notes are stubs with only a title and tags.

## Existing typed relations (important)

Long already writes **typed inline Dataview relations** inside note bodies, in the form `(relation:: [[Target]])`, usually as a line "This belongs to (belong-to:: [[X]])". These are explicit, user-authored typed edges and should be ingested as ground truth (and used as the extraction vocabulary + few-shot examples).

Observed vocabulary (each relation's side and names on the note page's compass are in `relations.compass` in `config.yaml`):

| Key | Meaning | Example |
| --- | --- | --- |
| `instance-of` | is a kind/instance of | Kinetic Friction → Friction force; HNSW → ANN |
| `belong-to` | is part of / branch of | Data Ingestion → Data Engineering Lifecycle |
| `contribute-to` | is a component/contributor of | Chánh Nghiệp → Bát Chánh Đạo; Inference → 8 Elements of reasoning |
| `support` | supports / enables | Metadata Management → Data Governance; Belief in Free Will… → Free Will |
| `lead-to` | causes / results in | Hypothesis → Scientific Theory; Vô Minh → Tham ái |
| `explain-for` | explains | Newton's 1st law → Inertia; GTD workflow → GTD |
| `compete-with` | alternative / rival | Monolith ↔ Microservice; Postgres Logical ↔ Physical Replication |
| `similar-to` | analogous | Torque → Force; Angular Position → Position |
| `opposite-to` | contrasts with | Apeiron → "Water is the primary element…" |
| `depend-on` | depends on | Gravity → Mass |
| `come-from` | derived from a source | GTD's 6 levels of focus → The 6 Horizons of Focus |
| `raise-question` | makes me wonder about | idea → question note |
| `analogous-to` | the same relationship in another domain (symmetric) | |

Notes: a line can hold several relations; occasionally written without a space (`belong-to::[[Mechanics]]`); alias links inside (`[[Approximate Nearest Neighbor - ANN|ANN]]`). Most evergreen notes don't have them yet, so the LLM extraction fills gaps for the rest.

Daily notes also carry inline fields (`material::`, `project::`, `area::`, `duration::`) that link time spent to literature/projects. Out of scope for phase 1 but a possible later "activity" layer.

## Language

Bilingual Vietnamese + English. Many Buddhist notes use `Vietnamese term - Pali term` titles (e.g. `Tham ái - Tanha`, `Vô Minh - Avijja`) with English aliases. Content of those notes is in Vietnamese. Use a multilingual embedding model (Qwen3-Embedding, see `project-plan.md`) and a multilingual extraction LLM; keep titles exactly as-is (Unicode, diacritics).


