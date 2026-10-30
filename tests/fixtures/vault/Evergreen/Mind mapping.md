---
aliases:
tags:
  - evergreen/method
---
Created: `= dateformat(this.file.ctime, "yyyy-MM-dd HH:mm")`
Updated: `= dateformat(this.file.mtime, "yyyy-MM-dd HH:mm")`
# Notes
- Mind mapping is a way to lay out ideas around a centre, which helps (supports:: [[Brainstorming|brainstorming sessions]]). This technique develops (contribute-to:: [[Visual thinking]])
- Common branch labels
	- `belong-to`: which group does the idea belong to?
	- `lead-to`: what does the idea cause?

# Activities
## Time Dashboard
```datacorejsx
const { MaterialActivityView } = await dc.require("Utilities/Scripts/DataCore/materialActivity.jsx");

return function View() {
	const fileName = dc.currentFile().$name;
	
	return <MaterialActivityView  fileName={fileName}/>
}
```

## Developing notes
- [x] Reformat the branches into relations #task/note [area:: Mind]
