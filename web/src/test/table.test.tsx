import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { counted, orphans, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const names = () =>
  screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0].textContent);

describe("feature tables", () => {
  it("hides empty orphans until the toggle is on, and keeps it in the URL", async () => {
    const user = userEvent.setup();
    renderApp("/evaluate/orphans", { "/knowledge/orphans": orphans });
    expect(await screen.findByText(counted("3 rows"))).toBeInTheDocument();
    expect(screen.queryByText("Empty")).not.toBeInTheDocument();
    await user.click(screen.getByLabelText("Show empty notes (1)"));
    expect(screen.getByText(counted("4 rows"))).toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent("empty=1");
  });

  it("sorts by a column and keeps the sort in the URL", async () => {
    const user = userEvent.setup();
    renderApp("/evaluate/orphans", { "/knowledge/orphans": orphans });
    await screen.findByText(counted("3 rows"));
    await user.click(screen.getByRole("button", { name: /Note/ }));
    expect(names()).toEqual(["Ada Tran", "Bốn mùa trong năm", "Cà phê"]);
    expect(screen.getByTestId("where")).toHaveTextContent("sort=path");
    await user.click(screen.getByRole("button", { name: /Words/ }));
    expect(names()).toEqual(["Bốn mùa trong năm", "Cà phê", "Ada Tran"]);
    expect(screen.getByTestId("where")).toHaveTextContent("sort=words&dir=desc");
  });

  it("filters by note name, ignoring case, and shows the row count", async () => {
    const user = userEvent.setup();
    renderApp("/evaluate/orphans", { "/knowledge/orphans": orphans });
    await screen.findByText(counted("3 rows"));
    await user.type(screen.getByLabelText("Filter rows"), "CÀ");
    expect(names()).toEqual(["Cà phê"]);
    expect(screen.getByText(counted("1 of 3"))).toBeInTheDocument();
    expect(screen.getByTestId("where").textContent).toContain("q=C%C3%80");
  });

  it("restores the filter from the URL", async () => {
    renderApp("/evaluate/orphans?q=ada", { "/knowledge/orphans": orphans });
    expect(await screen.findByText(counted("1 of 3"))).toBeInTheDocument();
    expect(screen.getByLabelText("Filter rows")).toHaveValue("ada");
  });
});
