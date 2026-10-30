---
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
| row | [[Recipe note\|recipe]] |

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

