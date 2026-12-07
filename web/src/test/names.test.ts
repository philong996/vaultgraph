import { describe, expect, it } from "vitest";
import { matchesWords, noteName, obsidianUrl, plain, relationName, searchWords, wordRanges } from "../names";

describe("names", () => {
  it("builds the Obsidian URL for a path with spaces and Vietnamese characters", () => {
    expect(obsidianUrl("My Vault", "Evergreen/Tham ái - Tanha.md")).toBe(
      "obsidian://open?vault=My%20Vault&file=Evergreen%2FTham%20%C3%A1i%20-%20Tanha",
    );
  });

  it("shows file names without .md", () => {
    expect(noteName("Literature/Sổ Tay Làm Vườn - Mai Le.md")).toBe("Sổ Tay Làm Vườn - Mai Le");
  });

  it("shows typed relations in the vault's form", () => {
    expect(relationName("BELONG_TO")).toBe("belong-to");
    expect(relationName("LINKS_TO")).toBe("LINKS_TO");
    expect(relationName("AUTHORED_BY")).toBe("AUTHORED_BY");
  });
});

describe("search matching", () => {
  it("drops case and accents, đ included", () => {
    expect(plain("Đường Tăng")).toBe("duong tang");
    expect(plain("CÀ PHÊ")).toBe("ca phe");
    expect(plain("Cà phê".normalize("NFD"))).toBe("ca phe");
  });

  it("needs every word, in any order", () => {
    expect(matchesWords("Cà phê phin - Phin coffee", searchWords("phin ca"))).toBe(true);
    expect(matchesWords("Cà phê phin", searchWords("ca tea"))).toBe(false);
    expect(matchesWords("anything", searchWords("   "))).toBe(true);
  });

  it("finds the words' ranges in the original text", () => {
    const text = "Uống cà phê, rồi cà phê nữa";
    expect(wordRanges(text, searchWords("ca phe")).map(([s, e]) => text.slice(s, e))).toEqual(["cà", "phê", "cà", "phê"]);
    expect(wordRanges("Đường", ["duong"])).toEqual([[0, 5]]);
  });
});
