import { Link, useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useTopicClusters } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { LabelMark, LABELS } from "../../components/LabelMark";
import { NoteLink } from "../../components/NoteLink";
import { ErrorBox, QueryState } from "../../components/QueryState";
import { noteName } from "../../names";
import { topicOf, TOPICS_PATH, topicUrl } from "../../topics";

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
const topicColumns = (total: number): Column<Topic>[] => [
  {
    key: "topic",
    label: "Topic",
    value: (t) => t.label,
    filterText: (t) => t.notes.map((n) => n.title).join(" "),
    render: (t) => (
      <span className="note-link">
        {t.label_type ? <LabelMark label={t.label_type} /> : null}
        <Link to={topicUrl(t.key)}>{t.label}</Link>
      </span>
    ),
  },
  { key: "size", label: "Notes", value: (t) => t.size, render: (t) => `${t.size} (${percent(t.size, total)})`, numeric: true, nowrap: true },
  ...LABELS.map((l): Column<Topic> => ({ key: l.toLowerCase(), label: l, value: (t) => t.by_label[l] ?? 0, numeric: true })),
  { key: "inside", label: "Links inside", value: (t) => t.links_inside, numeric: true },
  { key: "outside", label: "Links outside", value: (t) => t.links_outside, numeric: true },
];

const noteColumns: Column<TopicNote>[] = [
  { key: "path", label: "Note", value: (n) => noteName(n.path), render: (n) => <NoteLink path={n.path} label={n.label} /> },
  { key: "label", label: "Type", value: (n) => n.label, nowrap: true },
  { key: "subtype", label: "Subtype", value: (n) => n.subtype, nowrap: true },
  { key: "links", label: "Links in this topic", value: (n) => n.links, numeric: true },
];

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

// Where every note is, each count with its share of all the notes.
function Counts({ c }: { c: Clusters }) {
  const share = (n: number) => `(${percent(n, totalNotes(c))})`;
  return (
    <p className="muted" role="status" aria-label="Notes by topic">
      {count(c.topics.length, "topic")} · {count(c.in_topics, "note")} in a topic {share(c.in_topics)} · {c.in_small_groups} in{" "}
      {count(c.small_groups, "small group")} {share(c.in_small_groups)} ·{" "}
      <Link to="/evaluate/orphans?empty=1">{c.no_links} without links</Link> {share(c.no_links)}
    </p>
  );
}

function TopicList({ c }: { c: Clusters }) {
  return (
    <>
      <p className="lede">
        The topics your vault contains, found from how notes link to each other, whatever their folders and tags. Each is
        named after its most linked Evergreen or Reference note.
      </p>
      <Counts c={c} />
      <DataTable rows={c.topics} columns={topicColumns(totalNotes(c))} rowKey={(t) => t.key} caption="Topics" empty="No topics yet: they form once enough notes link to each other." />
    </>
  );
}

function OneTopic({ t, total }: { t: Topic; total: number }) {
  return (
    <>
      <nav className="breadcrumb" aria-label="Topic">
        <Link to={TOPICS_PATH}>All topics</Link>
      </nav>
      <h2>{t.label}</h2>
      <p className="muted">
        {count(t.size, "note")} ({percent(t.size, total)} of all notes) · {count(t.links_inside, "link")} inside the topic · {t.links_outside} to other topics
      </p>
      <DataTable rows={t.notes} columns={noteColumns} rowKey={(n) => n.path} caption="Notes in this topic" pageSize={PAGE_SIZE} />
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
          if (topic) return <OneTopic t={topic} total={totalNotes(c)} />;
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
