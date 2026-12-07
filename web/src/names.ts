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

// Search form, as plain() in text.py: lower-cased, accents removed, đ -> d,
// so "ca phe" finds "Cà phê". For matching what a person types, not for identity.
export function plain(s: string): string {
  return s.toLocaleLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d");
}

// The query's words in search form.
export function searchWords(query: string): string[] {
  return plain(query).split(/\s+/).filter(Boolean);
}

// Whether `text` holds every word of the query, in any order, with or without accents.
export function matchesWords(text: string, words: string[]): boolean {
  if (!words.length) return true;
  const t = plain(text);
  return words.every((w) => t.includes(w));
}

// Where the words occur in `text`, as [start, end) ranges of the original string,
// for highlighting "ca phe" inside "Cà phê". Overlapping ranges are merged.
export function wordRanges(text: string, words: string[]): [number, number][] {
  // Map each character of the plain form back to its character in `text`.
  let flat = "";
  const from: number[] = [];
  for (let i = 0; i < text.length; i++) {
    const p = plain(text[i]);
    for (const ch of p) {
      flat += ch;
      from.push(i);
    }
  }
  const ranges: [number, number][] = [];
  for (const w of words) {
    for (let at = flat.indexOf(w); at !== -1 && w; at = flat.indexOf(w, at + w.length)) {
      ranges.push([from[at], from[at + w.length - 1] + 1]);
    }
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const merged: [number, number][] = [];
  for (const r of ranges) {
    const last = merged[merged.length - 1];
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
    else merged.push([r[0], r[1]]);
  }
  return merged;
}
