"use client";
/**
 * CytoscapeGraph — interactive call/dependency graph using Cytoscape.js.
 * Data format: { nodes: [{data:{id,label,type}}, ...], edges: [{data:{source,target,weight}}, ...] }
 */
import { useEffect, useRef } from "react";
import { Spinner } from "@/components/ui";

interface GraphElement {
  data: {
    id: string;
    label?: string;
    source?: string;
    target?: string;
    type?: string;
    weight?: number;
    [key: string]: unknown;
  };
}

interface CytoscapeGraphProps {
  nodes: GraphElement[];
  edges: GraphElement[];
  onNodeClick?: (nodeId: string, data: Record<string, unknown>) => void;
  height?: string;
  layout?: "dagre" | "circle" | "cose" | "breadthfirst";
}

export function CytoscapeGraph({
  nodes,
  edges,
  onNodeClick,
  height = "500px",
  layout = "dagre",
}: CytoscapeGraphProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<unknown>(null);

  useEffect(() => {
    if (!containerRef.current || !nodes.length) return;

    let cancelled = false;

    (async () => {
      const [{ default: cytoscape }, { default: dagre }, { default: cytoscapeDagre }] =
        await Promise.all([
          import("cytoscape"),
          import("dagre").catch(() => ({ default: null })),
          import("cytoscape-dagre").catch(() => ({ default: null })),
        ]);

      if (cancelled) return;

      if (dagre && cytoscapeDagre) {
        // @ts-ignore
        cytoscape.use(cytoscapeDagre);
      }

      const cy = cytoscape({
        container: containerRef.current!,
        elements: [...nodes, ...edges],
        style: [
          {
            selector: "node",
            style: {
              "background-color": "#3b82f6",
              "label": "data(label)",
              "color": "#f8f9fa",
              "font-size": "11px",
              "text-valign": "center" as const,
              "text-halign": "center" as const,
              "width": "label",
              "height": "label",
              "padding": "8px",
              "shape": "round-rectangle",
              "border-width": 1,
              "border-color": "#1d4ed8",
            },
          },
          {
            selector: 'node[type="class"]',
            style: { "background-color": "#8b5cf6", "border-color": "#6d28d9" },
          },
          {
            selector: 'node[type="file"]',
            style: { "background-color": "#10b981", "border-color": "#059669" },
          },
          {
            selector: "edge",
            style: {
              "curve-style": "bezier",
              "target-arrow-shape": "triangle",
              "arrow-scale": 0.8,
              "line-color": "#4b5563",
              "target-arrow-color": "#4b5563",
              "width": 1.5,
              "opacity": 0.7,
            },
          },
          {
            selector: "node:selected",
            style: { "background-color": "#f59e0b", "border-color": "#d97706" },
          },
        ],
        layout: {
          name: layout === "dagre" && !dagre ? "breadthfirst" : layout,
          rankDir: "LR",
          nodeSep: 50,
          edgeSep: 10,
          rankSep: 100,
        } as any,
      });

      if (onNodeClick) {
        cy.on("tap", "node", (evt) => {
          const node = evt.target;
          onNodeClick(node.id(), node.data());
        });
      }

      cyRef.current = cy;
    })();

    return () => {
      cancelled = true;
      if (cyRef.current) {
        (cyRef.current as { destroy: () => void }).destroy();
        cyRef.current = null;
      }
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes, edges, layout]);

  return (
    <div
      ref={containerRef}
      className="w-full rounded-md border bg-[#0d1117]"
      style={{ height }}
    />
  );
}
