import { describe, expect, it } from "vitest";
import { noteName, obsidianUrl, relationName } from "../names";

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
