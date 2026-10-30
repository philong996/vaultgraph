---
aliases:
  - phin coffee
  - Phin
tags:
  - evergreen/concept
---
xyzCreated: `= dateformat(this.file.ctime, "yyyy-MM-dd HH:mm")`
Updated: `= dateformat(this.file.mtime, "yyyy-MM-dd HH:mm")`
# Notes
- Cà phê phin là cách pha cà phê nhỏ giọt bằng một chiếc phin bằng nhôm hoặc inox.

- Hương vị phụ thuộc vào [[Hạt cà phê - Coffee bean]] và [[Pha chế|cách pha]].
	- Nước sôi khoảng 90 độ, rót một ít để hạt cà phê nở trước.
	- Thời gian nhỏ giọt khoảng 4 đến 5 phút.

- Các kiểu uống phổ biến
	- [[Cà phê sữa đá]]
	- [[Bạc xỉu]]
	- [[Cà phê trứng]]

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
