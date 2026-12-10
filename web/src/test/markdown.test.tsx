import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Markdown, parse } from "../components/Markdown";

const depths = (src: string) => parse(src).map((l) => (l.kind === "blank" ? "-" : l.depth));

describe("markdown", () => {
  it("nests lines by the bullets above them, whatever the indent width", () => {
    expect(depths("- a\n\t- b\n\t\t- c\n\tunder b\n- d")).toEqual([0, 1, 2, 2, 0]);
    expect(depths("- a\n  - b\n    - c\n  - d")).toEqual([0, 1, 2, 1]);
    // A plain line continues the bullet above at its indent; after a blank line it doesn't.
    expect(depths("- a\nlazy\n\nafter")).toEqual([0, 1, "-", 0]);
    // An indented line with no bullet above is not nested.
    expect(depths("text\n    more")).toEqual([0, 0]);
  });

  it("renders bullets, numbers, tasks, and inline marks", () => {
    const { container } = render(
      <Markdown source={"- **bold** and *it* and `x*y*`\n\t1. [[Folder/Note.md#H|alias]] ~~old~~ ==hi==\n- [x] done\n![[Pic.png]]"} />,
    );
    const lines = [...container.querySelectorAll(".md-line")];
    expect(lines.map((l) => l.querySelector(".md-marker")?.textContent ?? "")).toEqual(["•", "1.", "•", ""]);
    expect(lines[0].querySelector("strong")?.textContent).toBe("bold");
    expect(lines[0].querySelector("em")?.textContent).toBe("it");
    expect(lines[0].querySelector("code")?.textContent).toBe("x*y*");
    expect(lines[1].querySelector(".md-wikilink")?.textContent).toBe("alias");
    expect(lines[1].querySelector("s")?.textContent).toBe("old");
    expect(lines[1].querySelector("mark")?.textContent).toBe("hi");
    expect(lines[1].getAttribute("style")).toContain("--depth: 1");
    expect(lines[2]).toHaveClass("md-done");
    expect(lines[2].querySelector(".md-task")?.textContent).toBe("☑");
    expect(lines[3].querySelector(".md-embed")?.textContent).toBe("Pic.png");
  });

  it("keeps fenced code as written", () => {
    const { container } = render(<Markdown source={"- a\n\t```python\n\tx = **1**\n\t```"} />);
    expect(container.querySelector("pre code")?.textContent).toBe("x = **1**");
    expect(container.querySelector("strong")).toBeNull();
  });
});
