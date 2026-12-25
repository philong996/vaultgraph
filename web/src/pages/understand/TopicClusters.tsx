import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Count, Num } from "../../components/Count";
import type { S } from "../../api/client";
import { useTopicClusters, useTopicMap } from "../../api/hooks";
import { type Column, DataTable, type RowGroup } from "../../components/DataTable";
import { LabelMark, LABELS } from "../../components/LabelMark";
import { NoteLink } from "../../components/NoteLink";
import { ErrorBox, QueryState } from "../../components/QueryState";
import { noteName } from "../../names";
import { NO_SUBTOPIC, topicOf, TOPICS_PATH, topicUrl } from "../../topics";
import { TopicName, namingHint } from "./TopicName";
import { touches } from "./topicMap/text";
import { TopicMap } from "./topicMap/TopicMap";
import { TopicTerritory } from "./topicMap/TopicTerritory";

const PAGE_SIZE = 50;

type Clusters = S["TopicClusters"];
type Topic = S["Topic"];
type TopicNote = S["TopicNote"];

// Every note is in one of the three counts, so together they are the vault's notes.
const totalNotes = (c: Clusters) => c.in_topics + c.in_small_groups + c.no_links;

// A whole percentage; a few notes are "<1%", not "0%".
function percent(n: number, total: number): string {
  const p = total ? (100 * n) / total : 0;
  return p > 0 && p < 1 ? "<1%" : `${Math.round(p)}%`;
}

// The rows come largest first. The filter box also matches the titles of a topic's notes.
// `edges` are the topic map's; without them, Linked topics is blank.
const topicColumns = (total: number, edges?: S["TopicEdge"][]): Column<Topic>[] => [
  {
    key: "topic",
    label: "Topic",
    value: (t) => t.label,
    filterText: (t) => t.notes.map((n) => n.title).join(" "),
    render: (t) => (
      <span className="note-link">
        {t.label_type ? <LabelMark label={t.label_type} /> : null}
        <Link to={topicUrl(t.key)} title={namingHint(t)}>{t.label}</Link>
      </span>
    ),
  },
  { key: "size", label: "Notes", value: (t) => t.size, render: (t) => `${t.size} (${percent(t.size, total)})`, numeric: true, nowrap: true },
  { key: "subtopics", label: "Subtopics", value: (t) => t.subtopics.length, numeric: true },
  ...LABELS.map((l): Column<Topic> => ({ key: l.toLowerCase(), label: l, value: (t) => t.by_label[l] ?? 0, numeric: true })),
  { key: "inside", label: "Links inside", value: (t) => t.links_inside, numeric: true },
  { key: "outside", label: "Links outside", value: (t) => t.links_outside, numeric: true },
  { key: "linked", label: "Linked topics", value: (t) => edges?.filter((e) => touches(e, t.key)).length, numeric: true },
];

const noteColumns: Column<TopicNote>[] = [
  { key: "path", label: "Note", value: (n) => noteName(n.path), render: (n) => <NoteLink path={n.path} label={n.label} /> },
  { key: "label", label: "Type", value: (n) => n.label, nowrap: true },
  { key: "subtype", label: "Subtype", value: (n) => n.subtype, nowrap: true },
  { key: "links", label: "Links in this topic", value: (n) => n.links, numeric: true },
];

// A split topic's notes by subtopic, then those in none. A subtopic can have its topic's
// key, so a group's key also holds the keys above it.
function subtopicGroups(t: Topic, above = ""): RowGroup[] | undefined {
  if (!t.subtopics.length) return undefined;
  const groups = t.subtopics.map((s): RowGroup => {
    const key = `${above}/${s.key}`;
    const named = s.notes.find((n) => n.path === s.key); // the note it is named after
    return {
      key,
      label: (
        <>
          {s.label_type ? <LabelMark label={s.label_type} hidden /> : null}
          <span title={namingHint(s)}>{s.label}</span>
        </>
      ),
      rows: new Set(s.notes.map((n) => n.path)),
      groups: subtopicGroups(s, key),
      cells: {
        label: s.label_type,
        subtype: named?.subtype,
        links: <span title={`${count(s.links_inside, "link")} inside this subtopic`}>{s.links_inside}</span>,
      },
    };
  });
  const grouped = new Set(groups.flatMap((g) => [...g.rows]));
  const rest = t.notes.filter((n) => !grouped.has(n.path)).map((n) => n.path);
  return rest.length ? [...groups, { key: `${above}/`, label: NO_SUBTOPIC, rows: new Set(rest) }] : groups;
}

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

// Where every note is, each count with its share of all the notes.
function Counts({ c }: { c: Clusters }) {
  const share = (n: number) => <>(<Num>{percent(n, totalNotes(c))}</Num>)</>;
  return (
    <p className="muted" role="status" aria-label="Notes by topic">
      <Count n={c.topics.length} one="topic" /> · <Count n={c.in_topics} one="note" /> in a topic {share(c.in_topics)} ·{" "}
      <Num>{c.in_small_groups}</Num> in <Count n={c.small_groups} one="small group" /> {share(c.in_small_groups)} ·{" "}
      <Link to="/evaluate/orphans?empty=1"><Num>{c.no_links}</Num> without links</Link> {share(c.no_links)}
    </p>
  );
}

function TopicList({ c }: { c: Clusters }) {
  const map = useTopicMap().data;
  const edges = map?.error ? undefined : map?.edges;
  return (
    <>
      <p className="lede">
        The topics your vault contains, found from how notes link to each other, whatever their folders and tags. Each is
        named after its broadest note, the one with the most of the topic's notes below it in the hierarchy, or after its
        most linked note when that covers too little of the topic.
      </p>
      <Counts c={c} />
      {c.topics.length ? <TopicMap clusters={c} /> : null}
      <DataTable rows={c.topics} columns={topicColumns(totalNotes(c), edges)} rowKey={(t) => t.key} caption="Topics" empty="No topics yet: they form once enough notes link to each other." />
    </>
  );
}

function OneTopic({ t, c }: { t: Topic; c: Clusters }) {
  const total = totalNotes(c);
  // The subtopic picked on the map: a key, null for the notes in none, undefined for them all.
  const [subtopic, setSubtopic] = useState<string | null>();
  const only = subtopic ? t.subtopics.find((s) => s.key === subtopic) : undefined;
  const groups = useMemo(() => (subtopic === undefined ? subtopicGroups(t) : only && subtopicGroups(only)), [t, subtopic, only]);
  const rows = useMemo(() => {
    if (subtopic === undefined) return t.notes;
    if (only) return t.notes.filter((n) => only.notes.some((o) => o.path === n.path));
    const grouped = new Set(t.subtopics.flatMap((s) => s.notes.map((n) => n.path)));
    return t.notes.filter((n) => !grouped.has(n.path));
  }, [t, subtopic, only]);
  return (
    <>
      <nav className="breadcrumb" aria-label="Topic">
        <Link to={TOPICS_PATH}>All topics</Link>
      </nav>
      <h2>{t.label}</h2>
      <p className="muted">
        <Count n={t.size} one="note" /> (<Num>{percent(t.size, total)}</Num> of all notes) · <Count n={t.links_inside} one="link" /> inside the topic ·{" "}
        <Num>{t.links_outside}</Num> to other topics
      </p>
      <TopicName t={only ?? t} what={only ? "subtopic" : "topic"} />
      <TopicTerritory topic={t} clusters={c} subtopic={subtopic} onSubtopic={setSubtopic} />
      <DataTable
        rows={rows}
        columns={noteColumns}
        rowKey={(n) => n.path}
        caption="Notes in this topic"
        pageSize={PAGE_SIZE}
        groups={groups}
        unit="note"
        controls={
          subtopic === undefined ? undefined : (
            <span className="filter-chip">
              Subtopic: {only?.label ?? NO_SUBTOPIC}
              <button type="button" aria-label="Show all the topic's notes" onClick={() => setSubtopic(undefined)}>✕</button>
            </span>
          )
        }
      />
    </>
  );
}

// The Topic clusters tab: the list, or the one topic holding the `topic` note of the URL.
export function TopicClusters() {
  const q = useTopicClusters();
  const [params] = useSearchParams();
  const note = params.get("topic");
  return (
    <section>
      <QueryState query={q}>
        {(c) => {
          if (c.error) return <ErrorBox error={new Error(`${c.error}. Topic clusters need the Graph Data Science plugin.`)} />;
          const topic = note ? topicOf(c, note) : undefined;
          if (topic) return <OneTopic key={topic.key} t={topic} c={c} />;
          return (
            <>
              {note ? <p className="notice">{noteName(note)} is not in a topic now. These are all the topics.</p> : null}
              <TopicList c={c} />
            </>
          );
        }}
      </QueryState>
    </section>
  );
}
