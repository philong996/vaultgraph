// A note's type as a small coloured tag (EVG, LIT, REF, ART), so it reads without a colour key.
// The tag text comes from CSS (data-abbr), so it never joins the note name in copied text;
// the full type is the tooltip and the accessible name.
const ABBR: Record<string, string> = { Evergreen: "EVG", Literature: "LIT", Reference: "REF", Artifact: "ART" };

export const LABELS = Object.keys(ABBR);

export function labelAbbr(label: string): string {
  return ABBR[label] ?? label.slice(0, 3).toUpperCase();
}

export function LabelMark({ label, hidden = false }: { label: string; hidden?: boolean }) {
  return (
    <span
      className={`label-mark label-${label.toLowerCase()}`}
      data-abbr={labelAbbr(label)}
      title={label}
      {...(hidden ? { "aria-hidden": true } : { role: "img", "aria-label": label })}
    />
  );
}

// The types a topic or subtopic has notes of, with how many, always in the same order.
export const byType = (by_label: Record<string, number>) => LABELS.filter((l) => by_label[l]).map((l): [string, number] => [l, by_label[l]]);
