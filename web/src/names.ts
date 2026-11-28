// How notes and relations are shown: file names without .md, relations in the vault's form.

export function noteName(path: string): string {
  const name = path.slice(path.lastIndexOf("/") + 1);
  return name.toLowerCase().endsWith(".md") ? name.slice(0, -3) : name;
}

export function obsidianUrl(vault: string, path: string): string {
  const file = path.toLowerCase().endsWith(".md") ? path.slice(0, -3) : path;
  return `obsidian://open?vault=${encodeURIComponent(vault)}&file=${encodeURIComponent(file)}`;
}

// Typed relations come from the vocabulary in lowercase-hyphen form: BELONG_TO -> belong-to.
// Built-in and frontmatter edge types (LINKS_TO, AUTHORED_BY, INVOLVES) keep their name.
const KEEP = new Set(["LINKS_TO", "AUTHORED_BY", "INVOLVES"]);

export function relationName(type: string): string {
  return KEEP.has(type) ? type : type.toLowerCase().replace(/_/g, "-");
}

// Compare text the way title_key does: NFC and case-folded.
export function fold(s: string): string {
  return s.normalize("NFC").toLocaleLowerCase();
}
