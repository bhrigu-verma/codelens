"use client";
/**
 * PR Review page — paste a diff, get AI review with inline comments.
 */
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { GitPullRequest, Plus, AlertCircle, CheckCircle, Clock } from "lucide-react";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Badge,
  Spinner,
  Textarea,
} from "@/components/ui";
import { prApi } from "@/lib/api";
import { useRepoStore } from "@/store";
import { severityVariant } from "@/lib/utils";

export default function ReviewPage() {
  const { repoId } = useRepoStore();
  const qc = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [diffContent, setDiffContent] = useState("");
  const [prNumber, setPrNumber] = useState("");

  const { data: reviews = [], isLoading } = useQuery({
    queryKey: ["reviews", repoId],
    queryFn: () => prApi.list(repoId!).then((r) => r.data),
    enabled: !!repoId,
    refetchInterval: (data) => {
      const hasPending = (data as unknown as Array<{ status: string }>)?.some(
        (r) => r.status === "pending" || r.status === "processing"
      );
      return hasPending ? 4000 : false;
    },
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      prApi.submit(repoId!, {
        pr_number: prNumber ? parseInt(prNumber) : undefined,
        diff_content: diffContent,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["reviews", repoId] });
      setShowForm(false);
      setDiffContent("");
      setPrNumber("");
    },
  });

  if (!repoId) {
    return (
      <div className="flex items-center justify-center h-full p-6">
        <Card className="p-8 text-center">
          <GitPullRequest className="h-12 w-12 mx-auto mb-4 text-muted-foreground" />
          <p className="text-muted-foreground">Select a repository to review PRs.</p>
        </Card>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">PR Review</h1>
          <p className="text-sm text-muted-foreground mt-1">
            AI-powered code review with security and quality checks
          </p>
        </div>
        <Button onClick={() => setShowForm(!showForm)}>
          <Plus className="h-4 w-4 mr-2" />
          New Review
        </Button>
      </div>

      {showForm && (
        <Card>
          <CardHeader><CardTitle>Submit PR for Review</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium">
                PR Number{" "}
                <span className="text-muted-foreground font-normal">(optional)</span>
              </label>
              <input
                type="number"
                className="flex h-10 w-32 rounded-md border border-input bg-transparent px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                placeholder="42"
                value={prNumber}
                onChange={(e) => setPrNumber(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">
                Git Diff{" "}
                <span className="text-muted-foreground font-normal">
                  (paste output of `git diff` or `git diff main...head`)
                </span>
              </label>
              <Textarea
                className="font-mono text-xs min-h-[240px]"
                placeholder={"diff --git a/src/app.py b/src/app.py\n--- a/src/app.py\n+++ b/src/app.py\n..."}
                value={diffContent}
                onChange={(e) => setDiffContent(e.target.value)}
              />
            </div>
            <div className="flex gap-2">
              <Button
                onClick={() => submitMutation.mutate()}
                loading={submitMutation.isPending}
                disabled={!diffContent.trim()}
              >
                Submit for Review
              </Button>
              <Button variant="outline" onClick={() => setShowForm(false)}>
                Cancel
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Reviews list */}
      {isLoading ? (
        <div className="flex justify-center h-20"><Spinner /></div>
      ) : reviews.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center py-12 gap-3">
            <GitPullRequest className="h-10 w-10 text-muted-foreground" />
            <p className="text-muted-foreground">No reviews yet.</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {(reviews as Array<Record<string, unknown>>).map((review) => (
            <ReviewCard key={review.id as string} review={review} />
          ))}
        </div>
      )}
    </div>
  );
}

function ReviewCard({ review }: { review: Record<string, unknown> }) {
  const [expanded, setExpanded] = useState(false);
  const output = review.review_output as Record<string, unknown> | null;

  const statusIcon =
    review.status === "completed" ? (
      <CheckCircle className="h-4 w-4 text-green-500" />
    ) : review.status === "failed" ? (
      <AlertCircle className="h-4 w-4 text-red-500" />
    ) : (
      <Clock className="h-4 w-4 text-amber-500 animate-pulse" />
    );

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            {statusIcon}
            <span className="font-medium">
              {review.pr_number ? `PR #${review.pr_number}` : "Manual Review"}
            </span>
            <Badge variant={review.status === "completed" ? "success" : "default"}>
              {review.status as string}
            </Badge>
          </div>
          {output && review.overall_score != null && (
            <div className="flex items-center gap-2">
              <span className="text-sm text-muted-foreground">Score</span>
              <span
                className={`text-lg font-bold ${
                  (review.overall_score as number) >= 7
                    ? "text-green-500"
                    : (review.overall_score as number) >= 4
                    ? "text-amber-500"
                    : "text-red-500"
                }`}
              >
                {(review.overall_score as number).toFixed(1)}/10
              </span>
            </div>
          )}
        </div>
      </CardHeader>

      {output && (
        <CardContent className="space-y-3 pt-0">
          {output.summary && (
            <p className="text-sm text-muted-foreground">{output.summary as string}</p>
          )}

          <Button
            variant="ghost"
            size="sm"
            onClick={() => setExpanded(!expanded)}
            className="text-xs"
          >
            {expanded ? "Hide details" : "Show details"}
          </Button>

          {expanded && (
            <div className="space-y-3">
              {(output.issues as Array<Record<string, unknown>> | null)?.map((issue, i) => (
                <div key={i} className="flex items-start gap-3 py-2 border-t">
                  <Badge variant={severityVariant(issue.severity as string)} className="flex-shrink-0">
                    {issue.severity as string}
                  </Badge>
                  <div>
                    <p className="text-sm font-medium">{issue.title as string}</p>
                    <p className="text-xs text-muted-foreground">{issue.message as string}</p>
                    {issue.suggestion && (
                      <p className="text-xs text-blue-400 mt-1">
                        💡 {issue.suggestion as string}
                      </p>
                    )}
                  </div>
                </div>
              ))}
              {(output.suggestions as string[] | null)?.map((s, i) => (
                <div key={i} className="flex gap-2 text-sm">
                  <span className="text-blue-400 flex-shrink-0">→</span>
                  <span>{s}</span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      )}
    </Card>
  );
}
