import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it } from "vitest";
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
