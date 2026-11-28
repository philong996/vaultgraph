import { Navigate, Route, Routes, useParams } from "react-router";
import { Layout } from "./components/Layout";
import { MostWanted } from "./pages/gaps/MostWanted";
import { OpenQuestions } from "./pages/gaps/OpenQuestions";
import { Orphans } from "./pages/gaps/Orphans";
import { ReadingGap } from "./pages/gaps/ReadingGap";
import { Health } from "./pages/health/Health";
import { Home } from "./pages/home/Home";
import { Rules } from "./pages/connections/Rules";
import { Note } from "./pages/note/Note";
import { Search } from "./pages/search/Search";
import { Hierarchy } from "./pages/structure/Hierarchy";
import { Hubs } from "./pages/structure/Hubs";
import { SECTIONS } from "./sections";

const PAGES: Record<string, Record<string, () => React.JSX.Element>> = {
  gaps: { "most-wanted": MostWanted, orphans: Orphans, "reading-gap": ReadingGap, "open-questions": OpenQuestions },
  structure: { hubs: Hubs, hierarchy: Hierarchy },
  connections: { rules: Rules },
};

// A section route: its tab's page, or a redirect to the first tab.
function SectionPage({ section }: { section: string }) {
  const { tab } = useParams();
  const s = SECTIONS.find((x) => x.id === section)!;
  const Page = tab ? PAGES[section][tab] : undefined;
  if (!Page) return <Navigate to={`${s.path}/${s.tabs[0].id}`} replace />;
  return <Page />;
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
        <Route path="search" element={<Search />} />
        <Route path="note" element={<Note />} />
        <Route path="health" element={<Health />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
