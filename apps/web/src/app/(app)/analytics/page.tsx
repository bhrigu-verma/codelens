"use client";
/**
 * Analytics page — complexity trends, hot files, issue breakdown.
 */
import { useQuery } from "@tanstack/react-query";
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Badge,
  Spinner,
} from "@/components/ui";
import { analysisApi } from "@/lib/api";
import { useRepoStore } from "@/store";
import { severityVariant, languageLabel } from "@/lib/utils";
import { BarChart3, Flame, Bug } from "lucide-react";

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#ef4444",
  high: "#f97316",
  medium: "#eab308",
  low: "#22c55e",
  info: "#3b82f6",
};

export default function AnalyticsPage() {
  const { repoId } = useRepoStore();

  const { data: summary, isLoading: loadingSummary } = useQuery({
    queryKey: ["analysis-summary", repoId],
    queryFn: () => analysisApi.summary(repoId!).then((r) => r.data),
    enabled: !!repoId,
  });

  const { data: hotFiles = [], isLoading: loadingHot } = useQuery({
    queryKey: ["hot-files", repoId],
    queryFn: () => analysisApi.hotFiles(repoId!, 10).then((r) => r.data),
    enabled: !!repoId,
  });

  const { data: issues = [], isLoading: loadingIssues } = useQuery({
    queryKey: ["issues", repoId],
    queryFn: () => analysisApi.issues(repoId!).then((r) => r.data),
    enabled: !!repoId,
  });

  if (!repoId) {
    return (
      <div className="flex items-center justify-center h-full p-6">
        <Card className="p-8 text-center">
          <BarChart3 className="h-12 w-12 mx-auto mb-4 text-muted-foreground" />
          <p className="text-muted-foreground">Select a repository to view analytics.</p>
        </Card>
      </div>
    );
  }

  // Issue breakdown by severity
  const issueBySeverity = ["critical", "high", "medium", "low", "info"].map((sev) => ({
    severity: sev,
    count: issues.filter((i: { severity: string }) => i.severity === sev).length,
  }));

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Analytics</h1>
        <p className="text-sm text-muted-foreground mt-1">Code quality metrics and trends</p>
      </div>

      {/* Summary cards */}
      {loadingSummary ? (
        <div className="flex justify-center h-20"><Spinner /></div>
      ) : summary && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard label="Files" value={summary.file_count ?? "—"} />
          <MetricCard
            label="Total LOC"
            value={summary.total_loc ? `${(summary.total_loc / 1000).toFixed(1)}k` : "—"}
          />
          <MetricCard
            label="Avg Complexity"
            value={summary.avg_cyclomatic_complexity?.toFixed(1) ?? "—"}
            note="cyclomatic"
          />
          <MetricCard
            label="Issues"
            value={summary.issue_count ?? 0}
            note="total"
          />
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Issue breakdown */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Bug className="h-4 w-4" />
              Issues by Severity
            </CardTitle>
          </CardHeader>
          <CardContent>
            {loadingIssues ? (
              <div className="flex justify-center h-40"><Spinner /></div>
            ) : (
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={issueBySeverity} barSize={30}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                  <XAxis dataKey="severity" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} />
                  <Tooltip
                    contentStyle={{ background: "#1e1e2e", border: "1px solid #333" }}
                  />
                  <Bar dataKey="count">
                    {issueBySeverity.map((entry) => (
                      <Cell
                        key={entry.severity}
                        fill={SEVERITY_COLORS[entry.severity] ?? "#6b7280"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        {/* Hot files */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Flame className="h-4 w-4 text-orange-500" />
              Hot Files (Change Frequency × Complexity)
            </CardTitle>
          </CardHeader>
          <CardContent>
            {loadingHot ? (
              <div className="flex justify-center h-40"><Spinner /></div>
            ) : (
              <div className="space-y-2">
                {(hotFiles as Array<Record<string, unknown>>).map((f, i) => (
                  <div key={i} className="flex items-center justify-between gap-2 text-sm">
                    <span className="font-mono text-xs truncate text-muted-foreground" title={f.file_path as string}>
                      {(f.file_path as string).split("/").slice(-2).join("/")}
                    </span>
                    <div className="flex items-center gap-2 flex-shrink-0">
                      <Badge variant="outline" className="text-xs">
                        {languageLabel(f.language as string || "")}
                      </Badge>
                      <Badge variant="warning" className="text-xs">
                        ×{f.change_frequency as number}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Issues list */}
      <Card>
        <CardHeader>
          <CardTitle>All Issues</CardTitle>
        </CardHeader>
        <CardContent>
          {loadingIssues ? (
            <Spinner />
          ) : (
            <div className="space-y-2 max-h-80 overflow-y-auto">
              {(issues as Array<Record<string, unknown>>).map((issue, i) => (
                <div key={i} className="flex items-start gap-3 py-2 border-b last:border-0">
                  <Badge
                    variant={severityVariant(issue.severity as string)}
                    className="flex-shrink-0"
                  >
                    {issue.severity as string}
                  </Badge>
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{issue.title as string}</p>
                    <p className="text-xs text-muted-foreground font-mono truncate">
                      {issue.file_path as string}
                      {issue.start_line != null ? `:${issue.start_line}` : ""}
                    </p>
                    {issue.message && (
                      <p className="text-xs text-muted-foreground mt-0.5">{issue.message as string}</p>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function MetricCard({
  label,
  value,
  note,
}: {
  label: string;
  value: string | number;
  note?: string;
}) {
  return (
    <Card>
      <CardContent className="pt-6">
        <p className="text-2xl font-bold">{value}</p>
        <p className="text-sm text-muted-foreground mt-1">
          {label}
          {note && <span className="ml-1 text-xs opacity-70">({note})</span>}
        </p>
      </CardContent>
    </Card>
  );
}
