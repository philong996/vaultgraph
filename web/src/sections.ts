// The five sections of the top bar and their tabs (specs/04-web-ui/spec.md, Navigation).
import type { S } from "./api/client";

type Summary = S["KnowledgeSummary"];

export interface Tab {
  id: string;
  label: string;
  // The count on the tab: what the tab shows first (empty notes hidden by default).
  count?: (s: Summary) => number;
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
  {
    id: "gaps",
    label: "Gaps",
    path: "/gaps",
    question: "Where is my knowledge thin?",
    tabs: [
      { id: "most-wanted", label: "Most-wanted", count: (s) => s.most_wanted },
      { id: "orphans", label: "Orphans", count: (s) => s.orphans - s.orphans_empty },
      { id: "reading-gap", label: "Reading gap", count: (s) => s.reading_gap - s.reading_gap_not_started },
      { id: "open-questions", label: "Open questions", count: (s) => s.open_questions },
    ],
  },
  {
    id: "structure",
    label: "Structure",
    path: "/structure",
    question: "What is the shape of my knowledge?",
    tabs: [
      { id: "hubs", label: "Hubs", count: (s) => s.hubs },
      { id: "hierarchy", label: "Hierarchy", count: (s) => s.hierarchy_roots },
    ],
  },
  {
    id: "connections",
    label: "Connections",
    path: "/connections",
    question: "Which relations are missing?",
    tabs: [{ id: "rules", label: "Rule candidates", count: (s) => s.rule_candidates }],
  },
  { id: "search", label: "Search", path: "/search", question: "Where do my notes talk about this?", tabs: [] },
];

export function sectionOf(pathname: string): Section | undefined {
  if (pathname === "/") return SECTIONS[0];
  return SECTIONS.find((s) => s.path !== "/" && (pathname === s.path || pathname.startsWith(`${s.path}/`)));
}

export function tabOf(section: Section, pathname: string): Tab | undefined {
  return section.tabs.find((t) => pathname === `${section.path}/${t.id}`);
}

// "Gaps › Orphans" for the note page's breadcrumb.
export function placeLabel(pathname: string): string | undefined {
  const section = sectionOf(pathname);
  if (!section) return undefined;
  const tab = tabOf(section, pathname);
  return tab ? `${section.label} › ${tab.label}` : section.label;
}
