"use client";
/**
 * Code Explorer — file tree + code viewer + call graph tab.
 */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PanelGroup, Panel, PanelResizeHandle } from "react-resizable-panels";
import {
  File,
  Folder,
  FolderOpen,
  GitBranch,
  Layers,
} from "lucide-react";
import { CodeViewer } from "@/components/code/CodeViewer";
import { CytoscapeGraph } from "@/components/graph/CytoscapeGraph";
import { Badge, Card, Spinner } from "@/components/ui";
import { analysisApi } from "@/lib/api";
import { useRepoStore } from "@/store";
import { languageLabel } from "@/lib/utils";
import { cn } from "@/lib/utils";
import api from "@/lib/api";

type FileNode = {
  id: string;
  file_path: string;
  language?: string;
  loc?: number;
  avg_complexity?: number;
};

type GraphNode = { data: { id: string; label: string; type?: string } };
type GraphEdge = { data: { source: string; target: string; id: string } };

export default function ExplorerPage() {
  const { repoId } = useRepoStore();
  const [selectedFile, setSelectedFile] = useState<FileNode | null>(null);
  const [fileContent, setFileContent] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"code" | "graph">("code");
  const [selectedNode, setSelectedNode] = useState<Record<string, unknown> | null>(null);

  const { data: files = [], isLoading } = useQuery<FileNode[]>({
    queryKey: ["files", repoId],
    queryFn: () => analysisApi.files(repoId!, 0, 500).then((r) => r.data),
    enabled: !!repoId,
  });

  const { data: graphData } = useQuery({
    queryKey: ["call-graph", repoId],
    queryFn: () => analysisApi.callGraph(repoId!).then((r) => r.data),
    enabled: !!repoId && activeTab === "graph",
  });

  const openFile = async (file: FileNode) => {
    setSelectedFile(file);
    setFileContent(null);
    try {
      const { data } = await api.get(`/files/${file.id}/content`);
      setFileContent(data.content);
    } catch {
      setFileContent("// File content not available");
    }
  };

  // Build a simple tree from flat file list
  const tree = buildTree(files);

  if (!repoId) {
    return (
      <div className="flex items-center justify-center h-full p-6">
        <Card className="p-8 text-center">
          <GitBranch className="h-12 w-12 mx-auto mb-4 text-muted-foreground" />
          <p className="text-muted-foreground">Select a repository from the Dashboard.</p>
        </Card>
      </div>
    );
  }

  const graphNodes: GraphNode[] = (graphData?.nodes ?? []).map((n: Record<string, unknown>) => ({
    data: { id: n.id as string, label: n.label as string, type: n.type as string },
  }));
  const graphEdges: GraphEdge[] = (graphData?.edges ?? []).map(
    (e: Record<string, unknown>, i: number) => ({
      data: {
        id: `e${i}`,
        source: e.source as string,
        target: e.target as string,
      },
    })
  );

  return (
    <div className="h-full">
      <PanelGroup direction="horizontal" className="h-full">
        {/* File tree */}
        <Panel defaultSize={22} minSize={14}>
          <div className="h-full flex flex-col border-r">
            <div className="px-4 py-2 border-b text-xs font-semibold text-muted-foreground uppercase tracking-wide">
              Files ({files.length})
            </div>
            {isLoading ? (
              <div className="flex justify-center p-8">
                <Spinner />
              </div>
            ) : (
              <div className="flex-1 overflow-y-auto py-2 px-1">
                <TreeNode
                  nodes={tree}
                  onFileClick={openFile}
                  selectedId={selectedFile?.id}
                />
              </div>
            )}
          </div>
        </Panel>

        <PanelResizeHandle className="w-1 bg-border hover:bg-primary/30 transition-colors" />

        {/* Main panel */}
        <Panel defaultSize={78}>
          <div className="h-full flex flex-col">
            {/* Tabs */}
            <div className="flex border-b px-4 gap-4">
              {(["code", "graph"] as const).map((tab) => (
                <button
                  key={tab}
                  className={cn(
                    "py-2 px-1 text-sm border-b-2 transition-colors",
                    activeTab === tab
                      ? "border-primary text-primary"
                      : "border-transparent text-muted-foreground hover:text-foreground"
                  )}
                  onClick={() => setActiveTab(tab)}
                >
                  {tab === "code" ? (
                    <span className="flex items-center gap-1"><File className="h-3.5 w-3.5" />Code</span>
                  ) : (
                    <span className="flex items-center gap-1"><Layers className="h-3.5 w-3.5" />Call Graph</span>
                  )}
                </button>
              ))}
            </div>

            <div className="flex-1 overflow-hidden">
              {activeTab === "code" ? (
                selectedFile ? (
                  <div className="h-full flex flex-col">
                    <div className="flex items-center gap-3 px-4 py-2 border-b bg-muted/30">
                      <span className="font-mono text-xs text-muted-foreground truncate">
                        {selectedFile.file_path}
                      </span>
                      {selectedFile.language && (
                        <Badge variant="outline" className="text-xs flex-shrink-0">
                          {languageLabel(selectedFile.language)}
                        </Badge>
                      )}
                      {selectedFile.loc != null && (
                        <span className="text-xs text-muted-foreground flex-shrink-0">
                          {selectedFile.loc} LOC
                        </span>
                      )}
                    </div>
                    <div className="flex-1 overflow-auto p-4">
                      {fileContent == null ? (
                        <div className="flex justify-center pt-20"><Spinner /></div>
                      ) : (
                        <CodeViewer
                          code={fileContent}
                          language={selectedFile.language}
                          filename={selectedFile.file_path.split("/").pop()}
                          maxHeight="100%"
                          className="h-full"
                        />
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="flex flex-col items-center justify-center h-full text-muted-foreground gap-2">
                    <File className="h-10 w-10" />
                    <p className="text-sm">Select a file from the tree</p>
                  </div>
                )
              ) : (
                <div className="h-full p-4">
                  {graphNodes.length > 0 ? (
                    <div className="h-full flex gap-4">
                      <CytoscapeGraph
                        nodes={graphNodes}
                        edges={graphEdges}
                        onNodeClick={(id, data) => setSelectedNode({ id, ...data })}
                        height="100%"
                      />
                      {selectedNode && (
                        <div className="w-64 flex-shrink-0 border rounded-md p-3 space-y-2 overflow-y-auto">
                          <h3 className="text-sm font-semibold">Node info</h3>
                          {Object.entries(selectedNode).map(([k, v]) => (
                            <div key={k} className="text-xs">
                              <span className="text-muted-foreground">{k}:</span>{" "}
                              <span className="font-mono">{String(v)}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="flex flex-col items-center justify-center h-full text-muted-foreground gap-2">
                      <Layers className="h-10 w-10" />
                      <p className="text-sm">Analysis required to view call graph</p>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </Panel>
      </PanelGroup>
    </div>
  );
}

// ─── Tree utilities ───────────────────────────────────────────────────────────

type TreeEntry = {
  name: string;
  file?: FileNode;
  children?: Map<string, TreeEntry>;
};

function buildTree(files: FileNode[]): Map<string, TreeEntry> {
  const root = new Map<string, TreeEntry>();
  for (const file of files) {
    const parts = file.file_path.split("/");
    let current = root;
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      if (!current.has(part)) {
        current.set(part, { name: part, children: new Map() });
      }
      const entry = current.get(part)!;
      if (i === parts.length - 1) {
        entry.file = file;
        entry.children = undefined;
      } else {
        current = entry.children!;
      }
    }
  }
  return root;
}

function TreeNode({
  nodes,
  depth = 0,
  onFileClick,
  selectedId,
}: {
  nodes: Map<string, TreeEntry>;
  depth?: number;
  onFileClick: (f: FileNode) => void;
  selectedId?: string;
}) {
  const [open, setOpen] = useState<Set<string>>(new Set());

  const toggle = (name: string) =>
    setOpen((prev) => {
      const next = new Set(prev);
      next.has(name) ? next.delete(name) : next.add(name);
      return next;
    });

  return (
    <>
      {Array.from(nodes.entries()).map(([name, entry]) => {
        const isDir = !!entry.children;
        const isOpen = open.has(name);
        const isSelected = entry.file?.id === selectedId;

        return (
          <div key={name}>
            <button
              className={cn(
                "flex items-center gap-1.5 w-full text-left py-0.5 px-2 rounded text-xs transition-colors",
                isSelected
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:text-foreground hover:bg-accent",
              )}
              style={{ paddingLeft: `${8 + depth * 12}px` }}
              onClick={() => {
                if (isDir) toggle(name);
                else if (entry.file) onFileClick(entry.file);
              }}
            >
              {isDir ? (
                isOpen ? (
                  <FolderOpen className="h-3.5 w-3.5 text-amber-500 flex-shrink-0" />
                ) : (
                  <Folder className="h-3.5 w-3.5 text-amber-500 flex-shrink-0" />
                )
              ) : (
                <File className="h-3.5 w-3.5 flex-shrink-0" />
              )}
              <span className="truncate">{name}</span>
            </button>
            {isDir && isOpen && entry.children && (
              <TreeNode
                nodes={entry.children}
                depth={depth + 1}
                onFileClick={onFileClick}
                selectedId={selectedId}
              />
            )}
          </div>
        );
      })}
    </>
  );
}
