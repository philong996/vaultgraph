import { Link } from "react-router";
import type { S } from "../../api/client";
import { Count, Num } from "../../components/Count";
import { noteName } from "../../names";

type Topic = S["Topic"];

// Rounded down, so a share just under the minimum never reads as the minimum.
function share(n: number, total: number): string {
  const p = (100 * n) / total;
  return p > 0 && p < 1 ? "<1%" : `${Math.floor(p)}%`;
}

// Without NoteLink's Obsidian icon, whose space would open a gap before the comma.
const Note = ({ path }: { path: string }) => <Link to={`/note?path=${encodeURIComponent(path)}`}>{noteName(path)}</Link>;

const minimum = (t: Topic) => `${Number((100 * t.naming.min_share).toFixed(1))}%`;

// Why a topic has its name, short enough for a tooltip.
export function namingHint(t: Topic): string {
  const { rule, links, broadest } = t.naming;
  if (rule === "hierarchy" && broadest) return `Named by hierarchy: ${broadest.below} of ${t.size} notes (${share(broadest.below, t.size)}) are below it`;
  return `Named by links: linked with ${links} of ${t.size} notes`;
}

// Why a topic or subtopic has its name, and how close its broadest note is to naming it.
export function TopicName({ t, what }: { t: Topic; what: "topic" | "subtopic" }) {
  const { rule, links, broadest } = t.naming;
  const below = broadest ? (
    <>
      <Num>{broadest.below}</Num> of the {what}'s <Num>{t.size}</Num> notes (<Num>{share(broadest.below, t.size)}</Num>) below it in the hierarchy
    </>
  ) : null;
  return (
    <p className="muted" role="note" aria-label={`Why this ${what} has its name`}>
      {what === "topic" ? "Named" : <>Subtopic “{t.label}” is named</>} after <Note path={t.key} />
      {rule === "hierarchy" ? (
        <>, its broadest note, with {below} (at least {minimum(t)} needed).</>
      ) : (
        <>
          , its most linked {t.label_type === "Evergreen" || t.label_type === "Reference" ? "Evergreen or Reference note" : "note"} (<Count n={links} one="link" /> here).{" "}
          {!broadest ? (
            "No note has others below it in the hierarchy."
          ) : (
            <>
              {broadest.path === t.key ? "It is also the broadest" : <>The broadest is <Note path={broadest.path} /></>}, with {below}: under the {minimum(t)} needed to name it.
            </>
          )}
        </>
      )}
    </p>
  );
}
