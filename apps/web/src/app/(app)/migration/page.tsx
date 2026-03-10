"use client";
/**
 * Migration page — AI-assisted code migration with per-file diff viewer.
 */
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Zap, Plus, ChevronDown, ChevronRight, CheckCircle, Clock, AlertCircle } from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Badge,
  Progress,
  Spinner,
} from "@/components/ui";
import { DiffViewer } from "@/components/code/DiffViewer";
import { migrationApi } from "@/lib/api";
import { useRepoStore } from "@/store";

const MIGRATION_TYPES = [
  { value: "python2to3", label: "Python 2 → 3", icon: "🐍" },
  { value: "js_to_ts", label: "JavaScript → TypeScript", icon: "📘" },
  { value: "cjs_to_esm", label: "CommonJS → ESM", icon: "🔄" },
  { value: "async_refactor", label: "Sync → Async/Await", icon: "⚡" },
  { value: "django_upgrade", label: "Django upgrade", icon: "🎸" },
  { value: "class_to_hooks", label: "React Class → Hooks", icon: "⚛️" },
];

interface FileDiff {
  file_path: string;
  original: string;
  migrated: string;
  explanation: string;
  status: string;
}

export default function MigrationPage() {
  const { repoId } = useRepoStore();
  const qc = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [migrationType, setMigrationType] = useState("js_to_ts");
  const [filesInput, setFilesInput] = useState("");
  const [expandedDiffs, setExpandedDiffs] = useState<Set<string>>(new Set());

  const { data: migrations = [], isLoading } = useQuery({
    queryKey: ["migrations", repoId],
    queryFn: () => migrationApi.list(repoId!).then((r) => r.data),
    enabled: !!repoId,
    refetchInterval: (data) => {
      const hasPending = (data as unknown as Array<{ status: string }>)?.some(
        (m) => m.status === "running" || m.status === "pending"
      );
      return hasPending ? 3000 : false;
    },
  });

  const startMutation = useMutation({
    mutationFn: () =>
      migrationApi.start(repoId!, {
        migration_type: migrationType,
        target_files: filesInput
          .split("\n")
          .map((f) => f.trim())
          .filter(Boolean),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["migrations", repoId] });
      setShowForm(false);
    },
  });

  const acceptMutation = useMutation({
    mutationFn: ({ migId }: { migId: string }) =>
      migrationApi.accept(repoId!, migId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["migrations", repoId] }),
  });

  const toggleDiff = (path: string) => {
    setExpandedDiffs((prev) => {
      const next = new Set(prev);
      next.has(path) ? next.delete(path) : next.add(path);
      return next;
    });
  };

  const STATUS_MAP: Record<string, { icon: React.ReactNode; variant: "success" | "warning" | "destructive" | "default" }> = {
    completed: { icon: <CheckCircle className="h-4 w-4 text-green-500" />, variant: "success" },
    partial: { icon: <AlertCircle className="h-4 w-4 text-amber-500" />, variant: "warning" },
    running: { icon: <Spinner className="h-4 w-4" />, variant: "default" },
    pending: { icon: <Clock className="h-4 w-4" />, variant: "default" },
    failed: { icon: <AlertCircle className="h-4 w-4 text-red-500" />, variant: "destructive" },
  };

  if (!repoId) {
    return (
      <div className="flex items-center justify-center h-full p-6">
        <Card className="p-8 text-center">
          <Zap className="h-12 w-12 mx-auto mb-4 text-muted-foreground" />
          <p className="text-muted-foreground">Select a repository to use migration tools.</p>
        </Card>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Code Migration</h1>
          <p className="text-sm text-muted-foreground mt-1">
            AI-powered code migrations with per-file diff preview
          </p>
        </div>
        <Button onClick={() => setShowForm(!showForm)}>
          <Plus className="h-4 w-4 mr-2" />
          New Migration
        </Button>
      </div>

      {/* New migration form */}
      {showForm && (
        <Card>
          <CardHeader><CardTitle>Start Migration</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {MIGRATION_TYPES.map((mt) => (
                <button
                  key={mt.value}
                  className={`flex items-center gap-2 px-3 py-2 rounded-md border text-sm transition-colors ${
                    migrationType === mt.value
                      ? "border-primary bg-primary/10 text-primary"
                      : "border-border hover:bg-accent"
                  }`}
                  onClick={() => setMigrationType(mt.value)}
                >
                  <span>{mt.icon}</span>
                  <span>{mt.label}</span>
                </button>
              ))}
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">
                Target files{" "}
                <span className="text-muted-foreground font-normal">
                  (one per line, relative to repo root)
                </span>
              </label>
              <textarea
                className="w-full h-24 rounded-md border border-input bg-transparent px-3 py-2 text-sm font-mono resize-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                placeholder={"src/app.py\nsrc/utils.py"}
                value={filesInput}
                onChange={(e) => setFilesInput(e.target.value)}
              />
            </div>
            <div className="flex gap-2">
              <Button
                onClick={() => startMutation.mutate()}
                loading={startMutation.isPending}
                disabled={!filesInput.trim()}
              >
                Start Migration
              </Button>
              <Button variant="outline" onClick={() => setShowForm(false)}>
                Cancel
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Migration list */}
      {isLoading ? (
        <div className="flex justify-center h-20"><Spinner /></div>
      ) : migrations.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center py-12 gap-3">
            <Zap className="h-10 w-10 text-muted-foreground" />
            <p className="text-muted-foreground">No migrations yet.</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {(migrations as Array<Record<string, unknown>>).map((mig) => {
            const st = STATUS_MAP[(mig.status as string) ?? "pending"] ?? STATUS_MAP.pending;
            return (
              <Card key={mig.id as string}>
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      {st.icon}
                      <span className="font-medium">{mig.migration_type as string}</span>
                      <Badge variant={st.variant}>{mig.status as string}</Badge>
                    </div>
                    {(mig.status === "completed" || mig.status === "partial") && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => acceptMutation.mutate({ migId: mig.id as string })}
                        loading={acceptMutation.isPending}
                      >
                        Accept All
                      </Button>
                    )}
                  </div>
                  {(mig.status === "running") && (
                    <Progress value={mig.progress as number} className="mt-2" />
                  )}
                </CardHeader>

                {/* Diffs */}
                {(mig.file_diffs as FileDiff[] | null)?.map((diff) => (
                  <div key={diff.file_path} className="border-t">
                    <button
                      className="flex items-center gap-2 w-full px-6 py-3 text-sm hover:bg-accent transition-colors"
                      onClick={() => toggleDiff(diff.file_path)}
                    >
                      {expandedDiffs.has(diff.file_path) ? (
                        <ChevronDown className="h-4 w-4" />
                      ) : (
                        <ChevronRight className="h-4 w-4" />
                      )}
                      <span className="font-mono text-xs">{diff.file_path}</span>
                    </button>
                    {expandedDiffs.has(diff.file_path) && (
                      <div className="px-6 pb-4 space-y-2">
                        {diff.explanation && (
                          <p className="text-sm text-muted-foreground">{diff.explanation}</p>
                        )}
                        <DiffViewer
                          oldCode={diff.original}
                          newCode={diff.migrated}
                          filename={diff.file_path}
                        />
                      </div>
                    )}
                  </div>
                ))}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
