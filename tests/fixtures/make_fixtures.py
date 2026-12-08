"""Write the synthetic fixture vault. Usage: uv run python tests/fixtures/make_fixtures.py tests/fixtures/vault

Titles and content are invented; the syntax and conventions follow the real vault.
Escapes: \t is a tab (nested bullets), \\| is a literal \| (table pipe).
"""

import sys
from pathlib import Path

DATES = 'Created: `= dateformat(this.file.ctime, "yyyy-MM-dd HH:mm")`\nUpdated: `= dateformat(this.file.mtime, "yyyy-MM-dd HH:mm")`\n'

ACTIVITIES = """# Activities
## Time Dashboard
```datacorejsx
const { MaterialActivityView } = await dc.require("Utilities/Scripts/DataCore/materialActivity.jsx");

return function View() {
\tconst fileName = dc.currentFile().$name;
\t
\treturn <MaterialActivityView  fileName={fileName}/>
}
```

## Developing notes
"""

LIT_ACTIVITIES = """# Activities
## Time Dashboard
```datacorejsx
const { MaterialActivityView } = await dc.require("Utilities/Scripts/DataCore/materialActivity.jsx");

return function View() {
\tconst fileName = dc.currentFile().$name;
\t
\treturn <MaterialActivityView  fileName={fileName}/>
}
```
## Consuming resources

"""

BOOK = "The Home Garden - Mai Le and Sam Ortiz"

NOTES = {
    # belong-to without a space, nested bullets, links to notes that don't exist yet
    "Evergreen/Photosynthesis.md": f"""---
aliases:
tags:
  - evergreen/concept
---
{DATES}# Notes
- It is a process of (belong-to::[[Plant Biology]]) that turns light into chemical energy. Plants need [[Light]] and water, and release oxygen.
- Inputs and outputs
\t- [[Chlorophyll]]
\t- [[Carbon Dioxide]]
\t- [[Glucose]]






{ACTIVITIES}""",

    # Vietnamese title + aliases, stray text before Created:, alias display link
    "Evergreen/Cà phê phin - Phin coffee.md": f"""---
aliases:
  - phin coffee
  - Phin
tags:
  - evergreen/concept
---
xyz{DATES}# Notes
- Cà phê phin là cách pha cà phê nhỏ giọt bằng một chiếc phin bằng nhôm hoặc inox.

- Hương vị phụ thuộc vào [[Hạt cà phê - Coffee bean]] và [[Pha chế|cách pha]].
\t- Nước sôi khoảng 90 độ, rót một ít để hạt cà phê nở trước.
\t- Thời gian nhỏ giọt khoảng 4 đến 5 phút.

- Các kiểu uống phổ biến
\t- [[Cà phê sữa đá]]
\t- [[Bạc xỉu]]
\t- [[Cà phê trứng]]

{ACTIVITIES}""",

    # several relations on one line, alias link inside a relation
    "Evergreen/Crop rotation.md": f"""---
aliases:
tags:
  - evergreen/method
---

{DATES}# Notes
- It is a method of growing different crops on the same land in planned seasons instead of one crop every year.

- This leads to (lead-to:: [[Soil Fertility]]) and (lead-to:: [[Pest Control]]) because each crop takes and returns different nutrients.

- This supports (supports:: [[Sustainable Farming|sustainable farming practice]])
""",

    # block ID at the end of a line
    "Evergreen/Moon phases.md": f"""---
parents:
tags:
  - evergreen/concept
---

{DATES}
# Notes
- There are 8 moon phases ^a1b2c3
\t- New moon
\t- Waxing crescent
\t- First quarter
\t- Waxing gibbous
\t- Full moon
\t- Waning gibbous
\t- Last quarter
\t- Waning crescent
""",

    # "# Visual" and empty "# MOC" (not kept), "# Note" (kept), an excalidraw embed
    "Evergreen/Solar System.md": """---
tags:
  - evergreen/model
aliases:
---
# Visual
![[Solar System diagram.excalidraw]]

# Note
- The solar system is the Sun and the bodies that orbit it
\t- eight planets
\t- dwarf planets, moons, asteroids, and comets

- Gravity from the Sun keeps the planets on nearly circular paths.





# MOC






""",

    # embed of a heading with |no-heading, link to a missing note
    "Evergreen/Recipe note.md": f"""---
aliases:
tags:
  - evergreen/concept
---
{DATES}
# Notes

It is one type of [[Reference Note]]
- Kitchen stations ![[Kitchen stations#Notes|no-heading]]
- Parts of a recipe:
\t- ingredients with amounts
\t- steps in order
\t- serving size
""",

    # embed target
    "Evergreen/Kitchen stations.md": f"""---
aliases:
tags:
  - evergreen/model
---
{DATES}# Notes
- Prep: cutting and measuring
- Cooking: stove and oven
- Plating: assembling the dish
""",

    # concept/analogy subtag, embed of a block in another note
    "Evergreen/Cây tre - bending without breaking.md": f"""---
aliases:
tags:
  - evergreen/concept/analogy
---

{DATES}# Notes
- [[Ca dao collection]], câu số 12 nói về cây tre trước gió bão.
\t- Cây tre cong mình theo gió nhưng không gãy. Đây là hình ảnh của sự mềm dẻo khi gặp khó khăn.
- Câu ca dao ![[Ca dao collection#^12]]
\t- Mềm dẻo không phải là yếu đuối, mà là biết thích nghi để tồn tại.







{ACTIVITIES}""",

    # no frontmatter, no headings
    "Evergreen/Bốn mùa trong năm.md": """Mùa xuân - cây cối đâm chồi
Mùa hạ - nắng nóng và mưa rào
Mùa thu - lá vàng rơi
Mùa đông - lạnh và khô""",

    # duplicate title (shorter path)
    "Evergreen/Fermentation.md": f"""---
aliases:
tags:
  - evergreen/concept
---
{DATES}# Notes
- Fermentation is a process where microbes turn sugars into acids, gases, or alcohol.
- It is used for [[Kimchi]], [[Yogurt]], and bread.
""",

    # tasks with inline fields in Notes and Activities, contribute-to
    "Evergreen/Scientific method.md": f"""---
aliases:
tags:
  - evergreen/method
---
{DATES}# Notes
- Steps
\t1. Ask a question
\t2. Form a [[Hypothesis]]
\t3. Run an experiment
\t4. Analyse the results
- [ ] Add an example experiment #task/note [area:: Mind] [effort:: background]
- This contributes to (contribute-to:: [[Critical Thinking]]) by testing ideas against evidence.

# Activities
## Time Dashboard
```datacorejsx
const {{ MaterialActivityView }} = await dc.require("Utilities/Scripts/DataCore/materialActivity.jsx");
```

## Developing notes
- [x] Write the atomic notes for each step #task/note [area:: Mind]
- [x] Review the hypothesis note #task/note [area:: Mind]
""",

    # two relations on one line, inline code that looks like a field
    "Evergreen/Mind mapping.md": f"""---
aliases:
tags:
  - evergreen/method
---
{DATES}# Notes
- Mind mapping is a way to lay out ideas around a centre, which helps (supports:: [[Brainstorming|brainstorming sessions]]). This technique develops (contribute-to:: [[Visual thinking]])
- Common branch labels
\t- `belong-to`: which group does the idea belong to?
\t- `lead-to`: what does the idea cause?

{ACTIVITIES}- [x] Reformat the branches into relations #task/note [area:: Mind]
""",

    # every remaining edge case in one note
    "Evergreen/Synthetic - Parser edge cases.md": """---
aliases: edge cases
tags: evergreen/method, other-tag
author: "[[Ada Tran]]"
---
stray textCreated: `= dateformat(this.file.ctime, "yyyy-MM-dd HH:mm")`
Updated: `= dateformat(this.file.mtime, "yyyy-MM-dd HH:mm")`
<%* tR += "templater output" %>
# Visual
![[Solar System diagram.excalidraw]]

# Notes
Intro line that links [[Fermentation]] by name, and [[Literature/Fermentation]] by path.
- Several links in one value (supports:: [[Crop rotation]], [[Photosynthesis]])
- Unknown key (inspired-by:: [[Moon phases]]) and a bracket field [area:: Mind]
- Inline query `$= dv.current().file.name` and code `[[Not A Link]]` are ignored
- Same-note link [[#Details]] and an image ![[soil layers.png]]
- A link with extension [[Photosynthesis.md|photosynthesis]] and a block ref [[Moon phases#^a1b2c3|phases]] ^own-block
- [ ] An open task with [[Task Target]] #task [effort:: focus]
belong-to:: [[Kitchen stations]]

| Table | Link |
| --- | --- |
| row | [[Recipe note\\|recipe]] |

```python
# not a heading
x = "[[Not A Link Either]]"
```

```dataview
LIST FROM [[Photosynthesis]]
```

## Details
<%
multi-line templater
%>
- Detail with a link to a missing note [[Concept To Research Later]]

# Activities
- [x] Done task [[Activity Link]] [area:: Mind]

# Dashboard
```datacorejsx
return <View/>
```

# MOC

""",

    # book with chapters: has_chapter fields, "# Content " with a trailing space, authors
    f"Literature/{BOOK}.md": f"""---
title: "The Home Garden - Growing Food\\r in Small Spaces"
author:
- '[[Mai Le]]'
- '[[Sam Ortiz]]'
published_year: 2021
tags:
- literature/book
status: consumed
---

# Summary
## Overview
- Authors
\t- [[Mai Le]] is a community gardener and teacher.
\t- [[Sam Ortiz]] is a soil scientist.
- What is the book about?
\t- How to grow vegetables on a balcony or in a small yard.
\t- It walks through the [[Garden Lifecycle]]


# Content
- (has_chapter:: [[{BOOK} - Chapter 1 Planning]])
- (has_chapter:: [[{BOOK} - Chapter 2 Soil Preparation]])
- (has_chapter:: [[{BOOK} - Chapter 3 Watering]])
- I skipped Chapters 4 to 7 because they repeat earlier chapters.
- (has_chapter:: [[{BOOK} - Chapter 8 Harvesting]])




# Activities
```datacorejsx
const {{ MaterialActivityView }} = await dc.require("Utilities/Scripts/DataCore/materialActivity.jsx");
```
## Consuming resources

""",

    # chapter: literature/chapter tag, empty Overview, image embed, block ID
    f"Literature/{BOOK} - Chapter 2 Soil Preparation.md": """---
aliases:
tags:
  - literature/chapter
status: consumed
---

# Summary
## Overview



# Content
- [[Soil Fertility]]
\t- Diagram![[soil layers.png]]
\t- Good soil holds water and air, and feeds the roots.
\t- Main steps
\t\t- Test the soil pH
\t\t- Add compost
\t\t- Loosen the top layer
\t- Compost is the cheapest way to improve any soil. ^k9x2q
- Soil vs. potting mix
\t- Potting mix is lighter and drains faster.
""",

    # chapter with a path link
    f"Literature/{BOOK} - Chapter 3 Watering.md": """---
aliases:
tags:
  - literature/chapter
status: consumed
---

# Summary
## Overview
- Water deeply and less often, early in the morning.

# Content
- Plan watering together with [[Evergreen/Crop rotation]]
- Mulch keeps the soil moist for longer.
""",

    # duplicate title (longer path)
    "Literature/Fermentation.md": """---
author: null
published_year: null
source: https://example.com/fermentation-basics
tags:
- literature/article
title: Fermentation basics
status: captured
---

# Summary
## Overview
- A short article on home fermentation and why it is safe.
""",

    # empty note: only frontmatter and Activities
    "Literature/Zero Waste Kitchen Tips.md": f"""---
author: null
published_year: null
source: https://example.com/zero-waste-kitchen
tags:
- literature/article
title: Zero Waste Kitchen Tips
status: captured
---



{LIT_ACTIVITIES}""",

    # Vietnamese book: authors, same-note block links, block IDs, two Summary subsections
    "Literature/Sổ Tay Làm Vườn - Mai Le.md": """---
title: Sổ Tay Làm Vườn
source:
author:
  - "[[Mai Le]]"
tags:
  - literature/book
published_year: 2019
aliases:
  - Gardening handbook
status: skimmed
---
# Summary
## Overview
Cuốn sách tiếp nối [[Vườn Nhỏ Trên Ban Công - Mai Le|Vườn Nhỏ Trên Ban Công]], hướng dẫn cách áp dụng [[Crop rotation|luân canh]] cho vườn nhà.
- Mục đích: giúp người mới trồng rau sạch tại nhà. ^pur-1

## Analytics and Evaluation
- **Purpose**
\t- [[#^pur-1]]: Trồng rau sạch tại nhà
- **Concepts**
\t- [[#^cpt-1]]: Đất tốt là nền tảng của vườn
\t- [[#^cpt-2| phân hữu cơ]] giúp cải tạo đất

# Content
- Đất tốt cần có phân hữu cơ ^cpt-1
- Phân hữu cơ làm từ rác nhà bếp ^cpt-2
""",

    # event: people frontmatter link, years property, link to a missing note
    "Reference/2019 - Mở quán cà phê.md": f"""---
aliases:
  - Coffee shop opening
tags:
  - reference/event
date: 2019-06
change_type: milestone
scale: moderate
people:
  - "[[Ada Tran]]"
years:
  - "[[2019]]"
---
{DATES}
# Visual

# Notes
6-2019 mở quán cà phê nhỏ đầu tiên, phục vụ [[Cà phê phin - Phin coffee|cà phê phin]].
Tiếp nối từ [[2018 - Học pha chế]].



{ACTIVITIES}""",

    # people note
    "Reference/Ada Tran.md": """---
tags:
  - reference/people
aliases:
  - Ada
occupation:
  - barista
  - gardener
year_of_birth: 1990
---
# Notes
## Basic Info
Fictional barista and gardener, used as a fixture person.

# Info
- Runs a small coffee shop and a balcony garden
""",

    # embed target with numbered block IDs
    "Reference/Ca dao collection.md": """---
tags:
  - reference/scripture
aliases:
---
# Notes
- Câu 11
\t  Ăn quả nhớ kẻ trồng cây. ^11
- Câu 12
\t  Tre già măng mọc. ^12
""",

    # excluded by name
    "Reference/Template - Reference Note.md": """---
aliases:
tags:
---
""",

    # code snippet: fenced bash inside a bullet must stay in the text
    "Artifact/git aliases.md": f"""---
aliases: null
tags:
- artifact/code-snippet
---

{DATES}# Visual

# Notes
- Add short aliases to the global git config
\t```bash
\tgit config --global alias.st status
\t
\tgit config --global alias.co checkout
\t```

""",

    # project: Context, Learnings, tasks in Activities, Dashboard, path link
    "Artifact/Community garden project.md": """---
years:
  - "[[2019]]"
tags:
  - artifact/project
active: true

---

# Context
Help the neighbourhood set up shared raised beds, using [[Evergreen/Fermentation]] for compost tea.

# Learnings
- Start with fewer beds and grow from there.

# Activities
## Building the beds
- [x] Buy wood for four beds #task [area:: Community] [effort:: focus]
- [x] Fill the beds with soil and compost #task [area:: Community] [effort:: focus]
\t- [x] Test the soil pH

# Dashboard
```datacorejsx
const { ProjectActivityView } = await dc.require("Utilities/Scripts/DataCore/projectActivity.jsx");
```
""",

    # preamble only (no headings), with code
    "Artifact/Vim motions.md": """Basic motions
```bash
w   # next word
b   # previous word
gg  # top of file
```
- Use [[Text Objects]] to change whole words.
""",

    # excluded: drawing
    "Artifact/Solar System diagram.excalidraw.md": """---

excalidraw-plugin: parsed
tags: [excalidraw]

---
==⚠  Switch to EXCALIDRAW VIEW in the MORE OPTIONS menu of this document. ⚠==


# Excalidraw Data

## Text Elements
Sun ^aaaa1111

Earth ^bbbb2222
""",

    # excluded folder
    "Plan-Journal/Years/2019.md": """---
tags: []
---
# 2019
""",
}

BINARIES = {"Utilities/Attachment/soil layers.png": b"PNG"}


def main(vault: Path) -> None:
    for rel, text in NOTES.items():
        p = vault / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    for rel, data in BINARIES.items():
        p = vault / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    print(f"wrote {len(NOTES) + len(BINARIES)} files to {vault}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
