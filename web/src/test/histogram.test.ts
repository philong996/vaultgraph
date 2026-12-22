import { describe, expect, it } from "vitest";
import { binCounts, binOf } from "../components/Histogram";

describe("binCounts", () => {
  it("counts a value at an edge in the bin above it, and the last bin is open", () => {
    expect(binCounts([0, 0.05, 0.1, 0.1, 0.25, 0.9], [0, 0.1, 0.2])).toEqual([2, 2, 2]);
  });

  it("finds the bin of one value", () => {
    expect([-1, 0, 0.1, 0.19, 5].map((v) => binOf(v, [0, 0.1, 0.2]))).toEqual([0, 0, 1, 1, 2]);
  });

  it("counts nothing for no values", () => {
    expect(binCounts([], [0, 1])).toEqual([0, 0]);
  });
});
