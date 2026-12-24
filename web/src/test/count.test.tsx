import { render } from "@testing-library/react";
import { expect, it } from "vitest";
import { Count } from "../components/Count";

it("sets the number apart from its word, which agrees with it", () => {
  const { container } = render(<p><Count n={1} one="row" /> · <Count n={0} one="cycle" /> · <Count n={2} one="connects" many="connect" /></p>);
  expect(container).toHaveTextContent("1 row · 0 cycles · 2 connect");
  expect([...container.querySelectorAll(".count-number")].map((e) => e.textContent)).toEqual(["1", "0", "2"]);
});
