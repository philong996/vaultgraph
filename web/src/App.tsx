import { Navigate, Route, Routes, useLocation, useParams } from "react-router";
import { Layout } from "./components/Layout";
import { MissingLinks } from "./pages/connect/MissingLinks";
import { Rules } from "./pages/connect/Rules";
import { MostWanted } from "./pages/evaluate/MostWanted";
import { OpenQuestions } from "./pages/evaluate/OpenQuestions";
import { Orphans } from "./pages/evaluate/Orphans";
import { ReadingGap } from "./pages/evaluate/ReadingGap";
import { Health } from "./pages/health/Health";
import { Home } from "./pages/home/Home";
import { Edges } from "./pages/edges/Edges";
import { Note } from "./pages/note/Note";
import { Notes } from "./pages/notes/Notes";
import { Search } from "./pages/recall/Search";
import { HierarchyFocus } from "./pages/understand/HierarchyFocus";
import { HierarchyIndex } from "./pages/understand/HierarchyIndex";
import { BridgeNotes } from "./pages/understand/BridgeNotes";
import { Hubs } from "./pages/understand/Hubs";
import { Relationship } from "./pages/understand/Relationship";
import { TopicClusters } from "./pages/understand/TopicClusters";
import { firstTab, MOVED, SECTIONS } from "./sections";

// Section -> tab -> page, in the feature map's groups (docs/feature-map.md).
const PAGES: Record<string, Record<string, () => React.JSX.Element>> = {
  connect: { "missing-links": MissingLinks, "logical-inference": Rules },
  understand: { "topic-clusters": TopicClusters, "bridge-notes": BridgeNotes, hubs: Hubs, hierarchy: HierarchyIndex, relationship: Relationship },
  evaluate: { "reading-gap": ReadingGap, "most-wanted": MostWanted, orphans: Orphans, "open-questions": OpenQuestions },
  recall: { search: Search },
};

// A section route: its tab's page, or a redirect to the first tab.
function SectionPage({ section }: { section: string }) {
  const { tab } = useParams();
  const s = SECTIONS.find((x) => x.id === section)!;
  const Page = tab ? PAGES[section][tab] : undefined;
  if (!Page) return <Navigate to={firstTab(s)} replace />;
  return <Page />;
}

// An old route: to its new place, with its query (filters, sort, search) kept.
function Moved({ to }: { to: string }) {
  const { search } = useLocation();
  return <Navigate to={to + search} replace />;
}

function NotFound() {
  return (
    <div className="error-box" role="alert">
      <strong>No page here</strong>
      <p>Pick a section from the top bar.</p>
    </div>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        {Object.keys(PAGES).map((id) => (
          <Route key={id} path={id}>
            <Route index element={<SectionPage section={id} />} />
            <Route path=":tab" element={<SectionPage section={id} />} />
          </Route>
        ))}
        {Object.entries(MOVED).map(([from, to]) => (
          <Route key={from} path={from} element={<Moved to={to} />} />
        ))}
        <Route path="understand/hierarchy/focus" element={<HierarchyFocus />} />
        <Route path="note" element={<Note />} />
        <Route path="notes" element={<Notes />} />
        <Route path="edges" element={<Edges />} />
        <Route path="health" element={<Health />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
