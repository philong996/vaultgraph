import cytoscape from "cytoscape";
import { useEffect, useRef } from "react";
import { useNavigate } from "react-router";
import type { S } from "../api/client";
import { noteName, relationName } from "../names";

function cssVar(name: string, fallback: string): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

// Parallel edges between two notes are drawn as one line with the typed relations as its label.
const NEAR_LABELS = 16;

export function mergeEdges(edges: S["GraphEdge"][]) {
  const byPair = new Map<string, { source: string; target: string; types: string[] }>();
  for (const e of edges) {
    const k = `${e.source}\u0000${e.target}`;
    const cur = byPair.get(k) ?? { source: e.source, target: e.target, types: [] };
    cur.types.push(e.type);
    byPair.set(k, cur);
  }
  return [...byPair.values()].map((p, i) => {
    const typed = p.types.filter((t) => t !== "LINKS_TO");
    return { id: `e${i}`, source: p.source, target: p.target, typed: typed.length > 0, label: typed.map(relationName).join(", ") };
  });
}

// The neighbourhood of a note: the center larger, nodes coloured by label, typed edges labelled.
export function GraphView({ graph }: { graph: S["Neighbourhood"] }) {
  const ref = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    if (!ref.current) return;
    const color = {
      Evergreen: cssVar("--evergreen", "#2f7d4f"),
      Literature: cssVar("--literature", "#3e63a8"),
      Reference: cssVar("--reference", "#9a6a1f"),
      Artifact: cssVar("--artifact", "#8a4b8f"),
    } as Record<string, string>;
    const ink = cssVar("--ink", "#1d2422");
    const muted = cssVar("--muted", "#5f6b66");
    const rule = cssVar("--rule-strong", "#b8c2bc");
    const bg = cssVar("--bg", "#f2f4f1");

    const nearCount = graph.nodes.filter((n) => n.ring === 1).length;
    const cy = cytoscape({
      container: ref.current,
      elements: [
        ...graph.nodes.map((n) => ({
          data: { id: n.path, name: noteName(n.path), color: color[n.label ?? ""] ?? muted, ring: n.ring },
          // Labels on the first ring only while they fit; the rest show on hover.
          classes: n.ring === 0 ? "center" : n.ring === 1 && nearCount <= NEAR_LABELS ? "near" : "far",
        })),
        ...mergeEdges(graph.edges).map((e) => ({ data: e, classes: e.typed ? "typed" : "plain" })),
      ],
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            width: 10,
            height: 10,
            label: "",
            color: ink,
            "font-family": "Be Vietnam Pro, system-ui, sans-serif",
            "font-size": 10,
            "text-valign": "bottom",
            "text-margin-y": 4,
            "text-background-color": bg,
            "text-background-opacity": 0.85,
            "text-background-padding": "2px",
            "text-wrap": "ellipsis",
            "text-max-width": "130px",
          },
        },
        { selector: "node.near", style: { label: "data(name)", width: 12, height: 12 } },
        {
          selector: "node.center",
          style: { label: "data(name)", width: 22, height: 22, "font-size": 12, "font-weight": 600, "border-width": 3, "border-color": bg },
        },
        { selector: "node.hover", style: { label: "data(name)", "z-index": 10, "text-max-width": "400px", "font-weight": 600 } },
        { selector: "edge", style: { width: 1, "line-color": rule, "curve-style": "bezier", opacity: 0.8 } },
        {
          selector: "edge.typed",
          style: {
            width: 1.8,
            "line-color": muted,
            "target-arrow-shape": "triangle",
            "target-arrow-color": muted,
            "arrow-scale": 0.7,
            label: "data(label)",
            "font-size": 9,
            color: muted,
            "text-rotation": "autorotate",
            "text-background-color": bg,
            "text-background-opacity": 0.9,
          },
        },
      ],
      // Rings around the center: the distance from the note is the layout.
      layout: {
        name: "concentric",
        concentric: (n: cytoscape.NodeSingular) => 10 - Number(n.data("ring")),
        levelWidth: () => 1,
        minNodeSpacing: 44,
        spacingFactor: 1.05,
        animate: false,
        padding: 30,
      },
      minZoom: 0.3,
      maxZoom: 3,
      wheelSensitivity: 0.3,
    });
    cy.on("mouseover", "node", (e) => {
      e.target.addClass("hover");
      ref.current?.style.setProperty("cursor", "pointer");
    });
    cy.on("mouseout", "node", (e) => {
      e.target.removeClass("hover");
      ref.current?.style.removeProperty("cursor");
    });
    cy.on("tap", "node", (e) => {
      const path = e.target.id();
      if (path !== graph.center) navigate(`/note?path=${encodeURIComponent(path)}`);
    });
    return () => cy.destroy();
  }, [graph, navigate]);

  return <div className="graph-view" ref={ref} role="img" aria-label={`Graph of ${graph.nodes.length} notes around ${noteName(graph.center)}`} />;
}
