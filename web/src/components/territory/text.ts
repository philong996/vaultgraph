// Text sizes without a DOM, so the layout is the same in a test, on a server, and in any browser.
// Widths are estimated a little wide; the drawn label is cut to its box by CSS, so an estimate
// that is off can't make two labels overlap.

const NARROW = /[iljtfrI1.,:;'’|!()[\] -]/;
const WIDE = /[mwMW@%—]/;

export function textWidth(text: string, size: number, bold = false): number {
  let em = 0;
  for (const ch of text.normalize("NFD").replace(/\p{M}/gu, "")) {
    if (NARROW.test(ch)) em += 0.36;
    else if (WIDE.test(ch)) em += 0.92;
    else if (ch !== ch.toLowerCase()) em += 0.72;
    else em += 0.6;
  }
  return Math.ceil(em * size * (bold ? 1.06 : 1));
}

// The text cut to `max` characters, "…" included.
export function shorten(text: string, max: number): string {
  const chars = [...text.normalize("NFC")];
  return chars.length <= max ? text : `${chars.slice(0, max - 1).join("").trimEnd()}…`;
}

// The text on at most two lines of about `max` characters, broken between words.
export function twoLines(text: string, max: number): string[] {
  if ([...text].length <= max) return [text];
  const words = text.split(/\s+/);
  let first = words.shift() ?? "";
  while (words.length && [...first].length + 1 + [...words[0]].length <= max) first += ` ${words.shift()}`;
  return words.length ? [shorten(first, max), shorten(words.join(" "), max)] : [shorten(first, max)];
}
