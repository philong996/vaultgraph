// One query hook per endpoint. Keys follow the route and its parameters.
import { useQuery } from "@tanstack/react-query";
import { getJson, type S } from "./client";

export const useHealth = () => useQuery({ queryKey: ["health"], queryFn: () => getJson<S["Health"]>("/health") });

export const useGraphHealth = () =>
  useQuery({ queryKey: ["graph-health"], queryFn: () => getJson<S["GraphHealth"]>("/graph-health") });

export const useMostWanted = () =>
  useQuery({ queryKey: ["knowledge", "most-wanted"], queryFn: () => getJson<S["MostWantedRow"][]>("/knowledge/most-wanted") });

export const useOrphans = () =>
  useQuery({ queryKey: ["knowledge", "orphans"], queryFn: () => getJson<S["OrphanRow"][]>("/knowledge/orphans") });

export const useReadingGap = () =>
  useQuery({ queryKey: ["knowledge", "reading-gap"], queryFn: () => getJson<S["ReadingGapRow"][]>("/knowledge/reading-gap") });

export const useOpenQuestions = () =>
  useQuery({
    queryKey: ["knowledge", "open-questions"],
    queryFn: () => getJson<S["OpenQuestionRow"][]>("/knowledge/open-questions"),
  });

export const useHubs = (limit = 50) =>
  useQuery({ queryKey: ["knowledge", "hubs", limit], queryFn: () => getJson<S["Hubs"]>("/knowledge/hubs", { limit }) });

export const useTopicClusters = () =>
  useQuery({ queryKey: ["knowledge", "topic-clusters"], queryFn: () => getJson<S["TopicClusters"]>("/knowledge/topic-clusters") });

export const useTopicMap = () =>
  useQuery({ queryKey: ["knowledge", "topic-map"], queryFn: () => getJson<S["TopicMap"]>("/knowledge/topic-map") });

// What joins the topics holding notes `a` and `b`; nothing is fetched without them.
export const useTopicMapEdge = (a = "", b = "") =>
  useQuery({
    queryKey: ["knowledge", "topic-map", "edge", a, b],
    queryFn: () => getJson<S["TopicEdgeDetail"]>("/knowledge/topic-map/edge", { a, b }),
    enabled: !!a && !!b,
  });

export const useBridgeNotes = () =>
  useQuery({ queryKey: ["knowledge", "bridge-notes"], queryFn: () => getJson<S["BridgeNotes"]>("/knowledge/bridge-notes") });

export const useHierarchyIndex = () =>
  useQuery({ queryKey: ["knowledge", "hierarchy"], queryFn: () => getJson<S["HierarchyIndex"]>("/knowledge/hierarchy") });

// `down`: levels below the note, null for every level. The previous answer stays on screen
// while another tree or depth loads, so the outline doesn't blink.
export const useHierarchyFocus = (path: string, root: string | null, down: number | null) =>
  useQuery({
    queryKey: ["knowledge", "hierarchy", "focus", path, root, down],
    queryFn: () =>
      getJson<S["HierarchyFocus"]>("/knowledge/hierarchy/focus", {
        path, ...(root ? { root } : {}), ...(down ? { down } : {}),
      }),
    enabled: !!path,
    placeholderData: (prev) => (prev?.path === path ? prev : undefined),
  });

export const useHierarchySearch = (q: string, limit: number) =>
  useQuery({
    queryKey: ["knowledge", "hierarchy", "search", q, limit],
    queryFn: () => getJson<S["HierarchyHit"][]>("/knowledge/hierarchy/search", { q, limit }),
    enabled: q.trim().length > 0,
  });

export const useRules = () =>
  useQuery({ queryKey: ["knowledge", "rules"], queryFn: () => getJson<S["Rule"][]>("/knowledge/rules") });

export const useMissingLinks = () =>
  useQuery({
    queryKey: ["suggestions", "missing-links"],
    queryFn: () => getJson<S["MissingLink"][]>("/suggestions/missing-links"),
  });

export const useCompass = (path: string) =>
  useQuery({
    queryKey: ["note", "compass", path],
    queryFn: () => getJson<S["Compass"]>("/note/compass", { path }),
    enabled: !!path,
  });

export const useLinkedNotes = (path: string) =>
  useQuery({
    queryKey: ["note", "linked", path],
    queryFn: () => getJson<S["LinkedNotes"]>("/note/linked", { path }),
    enabled: !!path,
  });

export const useNoteBlocks = (path: string) =>
  useQuery({
    queryKey: ["note", "blocks", path],
    queryFn: () => getJson<S["NoteBlocks"]>("/note/blocks", { path }),
    enabled: !!path,
  });

export const useBlocksEval = () =>
  useQuery({ queryKey: ["eval", "blocks"], queryFn: () => getJson<S["BlocksEval"]>("/eval/blocks") });

export const useMissingLinkEval = () =>
  useQuery({ queryKey: ["eval", "missing-links"], queryFn: () => getJson<S["MissingLinkEval"]>("/eval/missing-links") });

export const usePairDetail = (a: string, b: string) =>
  useQuery({
    queryKey: ["suggestions", "pair", a, b],
    queryFn: () => getJson<S["PairDetail"]>("/suggestions/pair", { a, b }),
    enabled: !!a && !!b,
  });

export const usePath = (a: string, b: string, hops?: number) =>
  useQuery({
    queryKey: ["path", a, b, hops ?? null],
    queryFn: () => getJson<S["PathExplanation"]>("/path", hops ? { a, b, hops } : { a, b }),
    enabled: !!a && !!b && a !== b,
  });

export const useSimilarNotes = (path: string) =>
  useQuery({
    queryKey: ["note", "similar", path],
    queryFn: () => getJson<S["SimilarNote"][]>("/note/similar", { path }),
    enabled: !!path,
  });

export const useFindNotes = (q: string) =>
  useQuery({
    queryKey: ["notes", q],
    queryFn: () => getJson<S["NoteRef"][]>("/notes", { q, limit: 12 }),
    enabled: q.trim().length > 0,
  });

export const useNoteList = () =>
  useQuery({ queryKey: ["notes", "all"], queryFn: () => getJson<S["NoteRow"][]>("/notes/all") });

export const useEdgeList = () =>
  useQuery({ queryKey: ["edges", "all"], queryFn: () => getJson<S["EdgeRow"][]>("/edges/all") });

export const useNote = (path: string) =>
  useQuery({ queryKey: ["note", path], queryFn: () => getJson<S["NoteDetail"]>("/note", { path }), enabled: !!path });

export const useNeighbourhood = (path: string, hops: number) =>
  useQuery({
    queryKey: ["neighbourhood", path, hops],
    queryFn: () => getJson<S["Neighbourhood"]>("/neighbourhood", { path, hops }),
    enabled: !!path,
  });

export type SearchMode = "vector" | "text";

export const useSearch = (q: string, mode: SearchMode) =>
  useQuery({
    queryKey: ["search", q, mode],
    queryFn: () => getJson<S["ChunkHit"][]>("/search", { q, mode, limit: 20 }),
    enabled: q.trim().length > 0,
  });
