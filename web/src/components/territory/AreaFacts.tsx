import type { S } from "../../api/client";
import { byType } from "../LabelMark";

const LARGEST = 3; // subtopics named

type Facts = Pick<S["MapSubtopic"], "size" | "by_label" | "links_inside"> & { links_outside?: number; subtopics?: { label: string; size: number }[] };

// The head of the card about a topic or subtopic on a map: its name, size, types, links, and
// largest subtopics. `about` is missing until it is loaded, and for notes in no subtopic.
export function AreaFacts({ name, parent, about, more }: {
  name: string;
  parent?: string; // the topic it is a subtopic of; without it, it is a topic
  about?: Facts;
  more?: string; // said after its links
}) {
  const links = about && [`${about.links_inside} inside`, parent === undefined && `${about.links_outside} to other topics`, more].filter(Boolean).join(", ");
  const subtopics = (parent === undefined && about?.subtopics) || [];
  return (
    <>
      <strong>{name}</strong>
      <span className="muted">{parent === undefined ? "Topic" : `Subtopic of ${parent}`}</span>
      {about ? (
        <dl>
          <div><dt>Notes</dt><dd>{about.size}: {byType(about.by_label).map(([l, n]) => `${n} ${l}`).join(", ")}</dd></div>
          <div><dt>Links</dt><dd>{links}</dd></div>
          {subtopics.length ? (
            <div><dt>Subtopics</dt><dd>{subtopics.slice(0, LARGEST).map((s) => `${s.label} (${s.size})`).join(", ")}{subtopics.length > LARGEST ? `, and ${subtopics.length - LARGEST} more` : ""}</dd></div>
          ) : null}
        </dl>
      ) : null}
    </>
  );
}
