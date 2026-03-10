"use client";
/**
 * DiffViewer — side-by-side or unified diff renderer.
 * Uses react-diff-viewer-continued.
 */
import dynamic from "next/dynamic";
import { Spinner } from "@/components/ui";

const ReactDiffViewer = dynamic(
  () => import("react-diff-viewer-continued"),
  {
    ssr: false,
    loading: () => (
      <div className="flex items-center justify-center h-40">
        <Spinner />
      </div>
    ),
  }
);

interface DiffViewerProps {
  oldCode: string;
  newCode: string;
  filename?: string;
  splitView?: boolean;
  language?: string;
}

export function DiffViewer({
  oldCode,
  newCode,
  filename,
  splitView = false,
}: DiffViewerProps) {
  return (
    <div className="rounded-md border overflow-hidden text-sm">
      {filename && (
        <div className="px-4 py-2 bg-muted border-b text-xs font-mono text-muted-foreground">
          {filename}
        </div>
      )}
      <ReactDiffViewer
        oldValue={oldCode}
        newValue={newCode}
        splitView={splitView}
        useDarkTheme
        styles={{
          variables: {
            dark: {
              diffViewerBackground: "#0d1117",
              addedBackground: "#1a2f1a",
              addedColor: "#3fb950",
              removedBackground: "#2f1a1a",
              removedColor: "#f85149",
              wordAddedBackground: "#2ea04326",
              wordRemovedBackground: "#f8514926",
              diffViewerTitleBackground: "#161b22",
              diffViewerTitleColor: "#8b949e",
              diffViewerTitleBorderColor: "#30363d",
            },
          },
        }}
      />
    </div>
  );
}
