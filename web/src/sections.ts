// The sections of the top bar and their tabs, grouped by the job they do as in
// docs/feature-map.md: Connect, Understand, Evaluate, Recall, and later Act,
// after Home and Graph health.
// Each tab is one feature, named as the feature map names it.
import type { S } from "./api/client";

type Summary = S["KnowledgeSummary"];

export interface Tab {
  id: string;
  label: string;
  // The count on the tab: what the tab shows first (empty notes hidden by default);
  // null when its data doesn't exist yet (no vector index for Suggested links).
  count?: (s: Summary) => number | null | undefined;
}

export interface Section {
  id: string;
  label: string;
  path: string;
  question: string;
  tabs: Tab[];
}

export const SECTIONS: Section[] = [
  { id: "home", label: "Home", path: "/", question: "Is the graph healthy, and what needs attention?", tabs: [] },
  // Not a feature map group: the checks every feature depends on, one page.
  { id: "health", label: "Graph health", path: "/health", question: "Is the graph built correctly?", tabs: [] },
  {
    id: "connect",
    label: "Connect",
    path: "/connect",
    question: "Which relationships are not written yet?",
    tabs: [
      { id: "missing-links", label: "Suggested links", count: (s) => s.missing_links },
      { id: "logical-inference", label: "Logical inference", count: (s) => s.rule_candidates },
    ],
  },
  {
    id: "understand",
    label: "Understand",
    path: "/understand",
    question: "What is the shape of my knowledge?",
    tabs: [
      { id: "hubs", label: "Hub notes", count: (s) => s.hubs },
      { id: "hierarchy", label: "Hierarchy", count: (s) => s.hierarchy_roots },
      { id: "relationship", label: "Relationship explanation" },
    ],
  },
  {
    id: "evaluate",
    label: "Evaluate",
    path: "/evaluate",
    question: "Where is my knowledge strong or weak?",
    tabs: [
      { id: "reading-gap", label: "Reading gap", count: (s) => s.reading_gap - s.reading_gap_not_started },
      { id: "most-wanted", label: "Most-wanted", count: (s) => s.most_wanted },
      { id: "orphans", label: "Orphans", count: (s) => s.orphans - s.orphans_empty },
      { id: "open-questions", label: "Open questions", count: (s) => s.open_questions },
    ],
  },
  {
    id: "recall",
    label: "Recall",
    path: "/recall",
    question: "What do my notes say about this?",
    tabs: [{ id: "search", label: "Search" }],
  },
];

// Routes from before the sections followed the feature map, kept so bookmarks still work.
export const MOVED: Record<string, string> = {
  "/gaps": "/evaluate/reading-gap",
  "/gaps/most-wanted": "/evaluate/most-wanted",
  "/gaps/orphans": "/evaluate/orphans",
  "/gaps/reading-gap": "/evaluate/reading-gap",
  "/evaluate/read-vs-written": "/evaluate/reading-gap",
  "/gaps/open-questions": "/evaluate/open-questions",
  "/structure": "/understand/hubs",
  "/structure/hubs": "/understand/hubs",
  "/structure/hierarchy": "/understand/hierarchy",
  "/connections": "/connect/logical-inference",
  "/connections/rules": "/connect/logical-inference",
  "/search": "/recall/search",
};

export function firstTab(section: Section): string {
  return section.tabs.length ? `${section.path}/${section.tabs[0].id}` : section.path;
}

export function sectionOf(pathname: string): Section | undefined {
  if (pathname === "/") return SECTIONS[0];
  return SECTIONS.find((s) => s.path !== "/" && (pathname === s.path || pathname.startsWith(`${s.path}/`)));
}

export function tabOf(section: Section, pathname: string): Tab | undefined {
  return section.tabs.find((t) => pathname === `${section.path}/${t.id}`);
}

// "Evaluate › Orphans" for the note page's breadcrumb.
export function placeLabel(pathname: string): string | undefined {
  if (pathname === "/notes") return "Notes";
  if (pathname === "/edges") return "Edges";
  const section = sectionOf(pathname);
  if (!section) return undefined;
  const tab = tabOf(section, pathname);
  return tab && section.tabs.length > 1 ? `${section.label} › ${tab.label}` : section.label;
}
