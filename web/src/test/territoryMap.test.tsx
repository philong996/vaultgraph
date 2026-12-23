import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";
import { TerritoryMap } from "../components/territory/TerritoryMap";
import { layoutTerritory, type TerritoryData } from "../components/territory/territoryLayout";

it("shows a hidden relation name while its line or its dot is hovered", () => {
  const ids = Array.from({ length: 26 }, (_, i) => `n${i}`);
  const data: TerritoryData = {
    continents: [{ id: "c", name: "Orchard" }],
    provinces: [{ id: "p", continent: "c", name: null }],
    dots: ids.map((id) => ({ id, province: "p", title: `Note ${id}`, label: null, href: "/" })),
    lines: ids.slice(0, 24).map((id) => ({ id: `r${id}`, from: "capital", to: { dot: id }, kind: "solid", label: `rel-${id}`, arrow: "to" })),
    capital: { province: "p", title: "This note" },
    seed: "a",
  };
  const at = layoutTerritory(data).lines.findIndex((l) => l.label?.hidden);
  const { container } = render(<MemoryRouter><TerritoryMap data={data} label="Map" /></MemoryRouter>);
  const name = `rel-n${at}`;
  expect(screen.queryByText(name)).not.toBeInTheDocument();

  const line = container.querySelectorAll(".territory-hit")[at];
  fireEvent.mouseEnter(line);
  expect(screen.getByText(name)).toBeInTheDocument();
  fireEvent.mouseLeave(line);
  expect(screen.queryByText(name)).not.toBeInTheDocument();

  fireEvent.focus(screen.getByRole("link", { name: `Note n${at}` }));
  expect(screen.getByText(name)).toBeInTheDocument();
});

const small: TerritoryData = {
  continents: [{ id: "c", name: "Orchard" }],
  provinces: [{ id: "p", continent: "c", name: null }],
  dots: [{ id: "a", province: "p", title: "Tea", label: null, href: "/" }],
  lines: [],
  capital: { province: "p", title: "This note" },
  seed: "a",
};
const level = () => screen.getByRole("button", { name: /^Zoom \d+%/ }).textContent;

it("zooms with the wheel, showing note names, and goes back to dots only", () => {
  render(<MemoryRouter><TerritoryMap data={small} label="Map" /></MemoryRouter>);
  const map = screen.getByRole("group", { name: "Map" });
  expect(screen.queryByText("Tea")).not.toBeInTheDocument();
  expect(fireEvent.wheel(map, { deltaY: -100 })).toBe(false); // the page stays
  expect(level()).toBe("128%");
  expect(screen.getByText("Tea")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /back to 100%/ }));
  expect(level()).toBe("100%");
  expect(screen.queryByText("Tea")).not.toBeInTheDocument();
});

it("leaves a scroll to the page when it began there, or zooms out no further", () => {
  let now = 1000;
  const wheel = (el: Element, deltaY: number, after: number) => {
    now += after;
    const e = new WheelEvent("wheel", { deltaY, bubbles: true, cancelable: true });
    vi.spyOn(e, "timeStamp", "get").mockReturnValue(now);
    fireEvent(el, e);
    return e.defaultPrevented;
  };
  render(<MemoryRouter><p>Page</p><TerritoryMap data={small} label="Map" /></MemoryRouter>);
  const map = screen.getByRole("group", { name: "Map" });
  expect(wheel(map, 100, 0)).toBe(false); // out, at 100%
  expect(wheel(screen.getByText("Page"), -100, 1000)).toBe(false);
  expect(wheel(map, -100, 50)).toBe(false); // the same scroll, the map now under the pointer
  expect(level()).toBe("100%");
  expect(wheel(map, -100, 1000)).toBe(true); // a new one
  expect(wheel(map, 100, 50)).toBe(true);
  expect(level()).toBe("100%");
  expect(wheel(map, 100, 50)).toBe(true); // its end doesn't move the page
});
