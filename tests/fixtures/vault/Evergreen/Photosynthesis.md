---
aliases:
tags:
  - evergreen/concept
---
Created: `= dateformat(this.file.ctime, "yyyy-MM-dd HH:mm")`
Updated: `= dateformat(this.file.mtime, "yyyy-MM-dd HH:mm")`
# Notes
- It is a process of (belong-to::[[Plant Biology]]) that turns light into chemical energy. Plants need [[Light]] and water, and release oxygen.
- Inputs and outputs
	- [[Chlorophyll]]
	- [[Carbon Dioxide]]
	- [[Glucose]]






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
