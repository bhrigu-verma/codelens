"use client";
/**
 * Dashboard page — repo list, add repo, analysis status.
 */
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  GitBranch,
  Plus,
  Loader2,
  CheckCircle,
  AlertCircle,
  Clock,
  Trash2,
  RefreshCw,
} from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Badge,
  Input,
  Progress,
  Spinner,
} from "@/components/ui";
import { reposApi } from "@/lib/api";
import { useRepoStore } from "@/store";
import { relativeTime } from "@/lib/utils";

const STATUS_ICONS: Record<string, React.ReactNode> = {
  completed: <CheckCircle className="h-4 w-4 text-green-500" />,
  running: <Loader2 className="h-4 w-4 text-blue-500 animate-spin" />,
  failed: <AlertCircle className="h-4 w-4 text-red-500" />,
  pending: <Clock className="h-4 w-4 text-amber-500" />,
  queued: <Clock className="h-4 w-4 text-amber-500" />,
};

export default function DashboardPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const { setRepo } = useRepoStore();
  const [showAdd, setShowAdd] = useState(false);
  const [url, setUrl] = useState("");
  const [token, setToken] = useState("");

  const { data: repos = [], isLoading } = useQuery({
    queryKey: ["repos"],
    queryFn: () => reposApi.list().then((r) => r.data),
    refetchInterval: 5000,
  });

  const addMutation = useMutation({
    mutationFn: () =>
      reposApi.add({ remote_url: url, access_token: token || undefined }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["repos"] });
      setShowAdd(false);
      setUrl("");
      setToken("");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => reposApi.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["repos"] }),
  });

  const reanalyzeMutation = useMutation({
    mutationFn: (id: string) => reposApi.reanalyze(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["repos"] }),
  });

  const openRepo = (repo: { id: string; name: string }) => {
    setRepo(repo.id, repo.name);
    router.push("/explorer");
  };

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Repositories</h1>
          <p className="text-muted-foreground text-sm mt-1">
            Add a repo and let CodeLens analyze it with AI.
          </p>
        </div>
        <Button onClick={() => setShowAdd(!showAdd)}>
          <Plus className="h-4 w-4 mr-2" />
          Add Repository
        </Button>
      </div>

      {/* Add repo form */}
      {showAdd && (
        <Card>
          <CardHeader>
            <CardTitle>Add Repository</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium">Git URL</label>
              <Input
                placeholder="https://github.com/owner/repo.git"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">
                Access Token{" "}
                <span className="text-muted-foreground font-normal">(optional, for private repos)</span>
              </label>
              <Input
                type="password"
                placeholder="ghp_xxxx"
                value={token}
                onChange={(e) => setToken(e.target.value)}
              />
            </div>
            <div className="flex gap-2">
              <Button
                onClick={() => addMutation.mutate()}
                loading={addMutation.isPending}
                disabled={!url.trim()}
              >
                Start Analysis
              </Button>
              <Button variant="outline" onClick={() => setShowAdd(false)}>
                Cancel
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Repo grid */}
      {isLoading ? (
        <div className="flex items-center justify-center h-40">
          <Spinner />
        </div>
      ) : repos.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 gap-4">
            <GitBranch className="h-12 w-12 text-muted-foreground" />
            <p className="text-muted-foreground">No repositories yet. Add your first one above.</p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {repos.map((repo: Record<string, unknown>) => (
            <Card
              key={repo.id as string}
              className="cursor-pointer hover:border-primary/50 transition-colors"
              onClick={() => openRepo(repo as { id: string; name: string })}
            >
              <CardHeader className="pb-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    {STATUS_ICONS[(repo.status as string) ?? "pending"]}
                    <span className="font-medium text-sm truncate">{repo.name as string}</span>
                  </div>
                  <div className="flex gap-1 flex-shrink-0">
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7"
                      onClick={(e) => {
                        e.stopPropagation();
                        reanalyzeMutation.mutate(repo.id as string);
                      }}
                      title="Re-analyze"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7 text-destructive hover:text-destructive"
                      onClick={(e) => {
                        e.stopPropagation();
                        deleteMutation.mutate(repo.id as string);
                      }}
                      title="Delete"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                {repo.status === "running" && (
                  <Progress value={(repo.progress as number) ?? 0} />
                )}
                <div className="grid grid-cols-2 gap-y-1 text-xs text-muted-foreground">
                  {repo.primary_language && (
                    <span>
                      <Badge variant="outline" className="text-xs h-5">
                        {repo.primary_language as string}
                      </Badge>
                    </span>
                  )}
                  {repo.file_count != null && (
                    <span className="text-right">{repo.file_count as number} files</span>
                  )}
                  {repo.total_loc != null && (
                    <span>{((repo.total_loc as number) / 1000).toFixed(1)}k LOC</span>
                  )}
                  {repo.issue_count != null && (
                    <span className="text-right text-amber-500">
                      {repo.issue_count as number} issues
                    </span>
                  )}
                </div>
                {repo.last_analyzed_at && (
                  <p className="text-xs text-muted-foreground">
                    Analyzed {relativeTime(repo.last_analyzed_at as string)}
                  </p>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
