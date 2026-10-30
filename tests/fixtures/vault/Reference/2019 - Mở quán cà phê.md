---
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
Created: `= dateformat(this.file.ctime, "yyyy-MM-dd HH:mm")`
Updated: `= dateformat(this.file.mtime, "yyyy-MM-dd HH:mm")`

# Visual

# Notes
6-2019 mở quán cà phê nhỏ đầu tiên, phục vụ [[Cà phê phin - Phin coffee|cà phê phin]].
Tiếp nối từ [[2018 - Học pha chế]].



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
