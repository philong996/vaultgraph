---
author: null
published_year: null
source: https://example.com/zero-waste-kitchen
tags:
- literature/article
title: Zero Waste Kitchen Tips
status: captured
---



# Activities
## Time Dashboard
```datacorejsx
const { MaterialActivityView } = await dc.require("Utilities/Scripts/DataCore/materialActivity.jsx");

return function View() {
	const fileName = dc.currentFile().$name;
	
	return <MaterialActivityView  fileName={fileName}/>
}
```
## Consuming resources

