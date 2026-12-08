import { useQueryClient } from "@tanstack/react-query";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { useHealth, useSummary } from "../api/hooks";
import { firstTab, SECTIONS, sectionOf } from "../sections";
import { GoToNote } from "./GoToNote";

function StatusDot() {
  const health = useHealth();
  const ok = health.data?.neo4j === true;
  const title = health.isPending
    ? "Checking the API…"
    : health.isError
      ? health.error.message
      : ok
        ? `Neo4j connected; last sync ${health.data?.last_synced_at ? new Date(health.data.last_synced_at).toLocaleString() : "never"}`
        : (health.data?.error ?? "Neo4j is not reachable");
  return (
    <Link to="/health" className={`status ${health.isPending ? "pending" : ok ? "ok" : "down"}`} title={title}>
      <span className="dot" aria-hidden="true" />
      <span className="visually-hidden">{title}</span>
      <span className="status-text">{ok ? "Connected" : health.isPending ? "" : "Offline"}</span>
    </Link>
  );
}

function TabBar() {
  const { pathname } = useLocation();
  const section = sectionOf(pathname);
  const summary = useSummary();
  if (!section || section.tabs.length < 2) return null;
  return (
    <nav className="tab-bar" aria-label={`${section.label} pages`}>
      {section.tabs.map((t) => (
        <NavLink key={t.id} to={`${section.path}/${t.id}`} className="tab">
          {t.label}
          {summary.data && t.count && t.count(summary.data) != null ? <span className="count">{t.count(summary.data)}</span> : null}
        </NavLink>
      ))}
    </nav>
  );
}

export function Layout() {
  const client = useQueryClient();
  const { pathname } = useLocation();
  const current = sectionOf(pathname);
  return (
    <div className="app">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="top-bar">
        <Link to="/" className="brand">
          vaultgraph
        </Link>
        <nav className="sections" aria-label="Sections">
          {SECTIONS.map((s) => (
            <NavLink
              key={s.id}
              to={firstTab(s)}
              className={() => `section${current?.id === s.id ? " active" : ""}`}
              aria-current={current?.id === s.id ? "page" : undefined}
            >
              {s.label}
            </NavLink>
          ))}
        </nav>
        <div className="top-tools">
          <GoToNote />
          <StatusDot />
          <button
            type="button"
            className="refresh"
            title="Reload every result from the API, after a sync"
            onClick={() => client.invalidateQueries()}
          >
            Refresh
          </button>
        </div>
      </header>
      <TabBar />
      <main id="main" className="content">
        <Outlet />
      </main>
    </div>
  );
}
