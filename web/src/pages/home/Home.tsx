import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useGraphHealth, useHealth, useHubs, useMostWanted, useRules, useSummary } from "../../api/hooks";
import { NoteLink } from "../../components/NoteLink";
import { ErrorBox } from "../../components/QueryState";
import { firstTab, SECTIONS, type Section } from "../../sections";
import type { ReactNode } from "react";

function HealthStrip() {
  const h = useHealth();
  const g = useGraphHealth();
  if (h.isError) return <ErrorBox error={h.error} />;
  if (h.data && !h.data.neo4j) return <ErrorBox error={new Error(`${h.data.error}. Start it with \`make up\`.`)} />;
  const failed = g.data?.checks.filter((c) => !c.passed) ?? [];
  return (
    <Link to="/health" className="health-strip">
      <span>
        Synced{" "}
        {h.data?.last_synced_at ? new Date(h.data.last_synced_at).toLocaleString() : "never"}
      </span>
      <span>{g.data ? `${g.data.notes} notes` : "…"}</span>
      <span>{g.data ? `${g.data.edges} edges` : "…"}</span>
      <span>{h.data?.chunks != null ? `${h.data.chunks} chunks` : "…"}</span>
      {g.data ? (
        failed.length ? (
          <span className="bad">{failed.length} of {g.data.checks.length} checks failed</span>
        ) : (
          <span className="good">{g.data.checks.length} of {g.data.checks.length} checks passed</span>
        )
      ) : null}
    </Link>
  );
}

function SectionCard({ section, preview }: { section: Section; preview: ReactNode }) {
  const summary = useSummary();
  return (
    <article className="section-card">
      <h2 className="question">
        <Link to={firstTab(section)}>{section.question}</Link>
      </h2>
      <ul className="card-tabs">
        {section.tabs.map((t) => (
          <li key={t.id}>
            <Link to={`${section.path}/${t.id}`}>
              <span className="card-count">{summary.data && t.count ? t.count(summary.data) : "–"}</span>
              <span>{t.label}</span>
            </Link>
          </li>
        ))}
      </ul>
      <div className="card-preview">{preview}</div>
    </article>
  );
}

function Top3<T>({ title, rows, render }: { title: string; rows?: T[]; render: (r: T) => ReactNode }) {
  if (!rows) return null;
  if (rows.length === 0) return <p className="muted">{title}: none.</p>;
  return (
    <>
      <p className="preview-title muted">{title}</p>
      <ol className="preview-list">{rows.slice(0, 3).map(render)}</ol>
    </>
  );
}

export function Home() {
  const [connect, understand, evaluate, recall] = ["connect", "understand", "evaluate", "recall"].map(
    (id) => SECTIONS.find((s) => s.id === id)!,
  );
  const wanted = useMostWanted();
  const hubs = useHubs(50);
  const rules = useRules();
  const [q, setQ] = useState("");
  const navigate = useNavigate();
  const candidates = rules.data?.flatMap((r) => r.rows);
  return (
    <div className="home">
      <HealthStrip />
      <div className="cards">
        <SectionCard
          section={connect}
          preview={
            <Top3
              title="Lines to paste"
              rows={candidates}
              render={(r) => (
                <li key={`${r.a}|${r.c}`}>
                  <NoteLink path={r.a} showLabel={false} /> <code>{r.suggest}</code>
                </li>
              )}
            />
          }
        />
        <SectionCard
          section={understand}
          preview={
            <Top3
              title="Top hubs"
              rows={hubs.data?.rows}
              render={(r) => (
                <li key={r.path}>
                  <NoteLink path={r.path} label={r.label} />
                </li>
              )}
            />
          }
        />
        <SectionCard
          section={evaluate}
          preview={
            <Top3
              title="Most linked notes not written yet"
              rows={wanted.data}
              render={(r) => (
                <li key={r.target}>
                  <span className="wanted">{r.target}</span> <span className="muted">{r.notes} links</span>
                </li>
              )}
            />
          }
        />
      </div>
      <form
        className="home-search"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          if (q.trim()) navigate(`${firstTab(recall)}?q=${encodeURIComponent(q.trim())}`);
        }}
      >
        <label htmlFor="home-q" className="question">{recall.question}</label>
        <div className="search-row">
          <input id="home-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="tham ái là gì, data lineage, …" />
          <button type="submit">Search</button>
        </div>
      </form>
    </div>
  );
}
