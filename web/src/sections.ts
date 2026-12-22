// The sections of the top bar and their tabs, grouped by the job they do as in
// docs/feature-map.md: Connect, Understand, Evaluate, Recall, after Home and
// Graph health.
// Each tab is one feature, named as the feature map names it.

export interface Tab {
  id: string;
  label: string;
  // What the tab is for, in one short sentence from the feature's question in the
  // feature map; the tab's page has the details. Shown on Home and as the tab's tooltip.
  description: string;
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
      { id: "missing-links", label: "Suggested links", description: "Pairs of notes about related things that aren't linked yet: links worth writing." },
      { id: "logical-inference", label: "Logical inference", description: "Relationships inferred by rules from the ones you wrote." },
    ],
  },
  {
    id: "understand",
    label: "Understand",
    path: "/understand",
    question: "What is the shape of my knowledge?",
    tabs: [
      { id: "topic-clusters", label: "Topic clusters", description: "The topics your vault contains, and how they relate to each other." },
      { id: "bridge-notes", label: "Bridge notes", description: "The notes that connect separate topics." },
      { id: "hubs", label: "Hub notes", description: "Your core ideas: the notes most links lead to." },
      { id: "hierarchy", label: "Hierarchy", description: "Where a note sits in the trees of belong-to, instance-of and contribute-to relations." },
      { id: "relationship", label: "Relationship explanation", description: "The shortest paths from note A to note B." },
    ],
  },
  {
    id: "evaluate",
    label: "Evaluate",
    path: "/evaluate",
    question: "Where is my knowledge strong or weak?",
    tabs: [
      { id: "reading-gap", label: "Reading gap", description: "Literature notes you've read but not yet turned into Evergreen notes, block by block." },
      { id: "most-wanted", label: "Most-wanted", description: "Notes you link to but haven't written, ranked by how many notes want them." },
      { id: "orphans", label: "Orphans", description: "Notes with no link in or out." },
      { id: "open-questions", label: "Open questions", description: "Question notes with no argument or theory linked yet." },
    ],
  },
  {
    id: "recall",
    label: "Recall",
    path: "/recall",
    question: "What do my notes say about this?",
    tabs: [
      { id: "search", label: "Search", description: "Find passages by meaning or by words, in Vietnamese or English, with or without accents." },
    ],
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
  // A tab's own pages below it (the Hierarchy's focus page) count as the tab.
  return section.tabs.find((t) => pathname === `${section.path}/${t.id}` || pathname.startsWith(`${section.path}/${t.id}/`));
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
