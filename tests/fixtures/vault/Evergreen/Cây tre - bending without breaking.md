---
aliases:
tags:
  - evergreen/concept/analogy
---

Created: `= dateformat(this.file.ctime, "yyyy-MM-dd HH:mm")`
Updated: `= dateformat(this.file.mtime, "yyyy-MM-dd HH:mm")`
# Notes
- [[Ca dao collection]], câu số 12 nói về cây tre trước gió bão.
	- Cây tre cong mình theo gió nhưng không gãy. Đây là hình ảnh của sự mềm dẻo khi gặp khó khăn.
- Câu ca dao ![[Ca dao collection#^12]]
	- Mềm dẻo không phải là yếu đuối, mà là biết thích nghi để tồn tại.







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
