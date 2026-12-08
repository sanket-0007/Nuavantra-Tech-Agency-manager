import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquare, Users } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { AdminNav } from "@/components/shell/AdminNav";
import { api, ApiError } from "@/lib/api";
import type { DailyReport, Paged, TimeEntry } from "@/lib/types";

function ReviewBox({
  report,
  onReviewed
}: {
  report: DailyReport;
  onReviewed: () => void;
}) {
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);

  const review = useMutation({
    mutationFn: () =>
      api<DailyReport>(`/daily-reports/${report.id}/review`, {
        method: "POST",
        body: { comment: comment.trim() }
      }),
    onSuccess: () => {
      setComment("");
      setError(null);
      onReviewed();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  if (report.status === "reviewed") {
    return (
      <div
        className="mt-3 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
        data-testid={`reviewed-${report.id}`}
      >
        <p className="font-semibold">Your review</p>
        <p className="mt-1 whitespace-pre-wrap">{report.reviewComment}</p>
      </div>
    );
  }

  return (
    <form
      className="mt-3 space-y-2"
      data-testid={`review-form-${report.id}`}
      onSubmit={(e) => {
        e.preventDefault();
        if (!comment.trim()) {
          setError("Write a comment first.");
          return;
        }
        review.mutate();
      }}
    >
      <Label htmlFor={`rc-${report.id}`}>Review comment</Label>
      <textarea
        id={`rc-${report.id}`}
        className="min-h-[70px] w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        placeholder="Great work — next time add the metrics you touched."
        maxLength={2000}
      />
      {error && <Alert variant="error">{error}</Alert>}
      <Button
        type="submit"
        size="sm"
        disabled={review.isPending}
        data-testid={`review-submit-${report.id}`}
      >
        <MessageSquare className="h-3.5 w-3.5" aria-hidden />
        {review.isPending ? "Sending…" : "Send review"}
      </Button>
    </form>
  );
}

export function AdminReportsPage() {
  const qc = useQueryClient();
  const [authorFilter, setAuthorFilter] = useState("");

  const reportsQuery = useQuery({
    queryKey: ["daily-reports", "all", authorFilter],
    queryFn: () =>
      api<Paged<DailyReport>>(
        `/daily-reports?limit=50${authorFilter ? `&authorUid=${authorFilter}` : ""}`
      )
  });
  const entriesQuery = useQuery({
    queryKey: ["time-entries", "all"],
    queryFn: () => api<Paged<TimeEntry>>("/time-entries?limit=100")
  });
  const employeesQuery = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<Paged<{ uid: string; displayName?: string | null; email: string }>>(
      "/employees"
    )
  });

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["daily-reports"] });
    void qc.invalidateQueries({ queryKey: ["notifications"] });
  };

  if (reportsQuery.isLoading) return <LoadingBlock />;
  if (reportsQuery.isError) {
    return (
      <PageError
        message={
          reportsQuery.error instanceof ApiError
            ? `Couldn't load reports: ${reportsQuery.error.message}`
            : "Couldn't load reports — unknown error."
        }
        onRetry={() => void reportsQuery.refetch()}
      />
    );
  }

  const nameOf = (uid: string) => {
    const emp = employeesQuery.data?.items.find((e) => e.uid === uid);
    return emp?.displayName || emp?.email || uid;
  };

  // time totals per team member (from the full entries list)
  const totals = new Map<string, number>();
  for (const e of entriesQuery.data?.items ?? []) {
    totals.set(e.uid, Math.round(((totals.get(e.uid) ?? 0) + e.hours) * 100) / 100);
  }

  const reports = reportsQuery.data?.items ?? [];

  return (
    <DashboardShell workspaceLabel="Reports">
      <AdminNav />
      <div className="mx-auto w-full max-w-4xl space-y-5 px-4 pb-16 sm:px-6">
        <div>
          <h1 className="text-xl font-semibold text-slate-800 dark:text-slate-100">
            Team reports & time
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Review daily write-ups with a comment and keep an eye on logged hours.
          </p>
        </div>

        {/* team time totals */}
        <Card className="p-4" data-testid="team-time">
          <CardTitle className="flex items-center gap-2 text-sm">
            <Users className="h-4 w-4" aria-hidden /> Time logged (recent entries)
          </CardTitle>
          {totals.size === 0 ? (
            <p className="mt-2 text-sm text-slate-500">No time entries yet.</p>
          ) : (
            <ul className="mt-3 flex flex-wrap gap-3">
              {[...totals.entries()].map(([uid, hours]) => (
                <li
                  key={uid}
                  className="rounded-lg bg-slate-50 px-3 py-2 text-sm dark:bg-slate-800/60"
                >
                  <span className="font-medium text-slate-700 dark:text-slate-200">
                    {nameOf(uid)}
                  </span>
                  <span className="ml-2 text-slate-500">{hours}h</span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        {/* filter by author */}
        <Card className="p-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[220px] flex-1">
              <Label htmlFor="author-filter">Author</Label>
              <select
                id="author-filter"
                data-testid="author-filter"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
                value={authorFilter}
                onChange={(e) => setAuthorFilter(e.target.value)}
              >
                <option value="">Everyone</option>
                {(employeesQuery.data?.items ?? []).map((e) => (
                  <option key={e.uid} value={e.uid}>
                    {e.displayName || e.email}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </Card>

        {/* review queue */}
        {reports.length === 0 ? (
          <Card className="p-8 text-center">
            <CardTitle>No reports yet</CardTitle>
            <CardDescription className="mt-1">
              Employee daily reports will show up here for review.
            </CardDescription>
          </Card>
        ) : (
          <ul className="space-y-4" data-testid="report-list">
            {reports.map((r) => (
              <li key={r.id}>
                <Card className="p-5" data-testid="report-item" data-report-id={r.id}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold text-slate-800 dark:text-slate-100">
                        {nameOf(r.authorUid)}
                      </p>
                      <p className="mt-0.5 text-sm text-slate-500">
                        {r.date}
                        {r.clientId ? ` · client ${r.clientId}` : ""}
                      </p>
                    </div>
                    <Badge variant={r.status === "reviewed" ? "success" : "warning"}>
                      {r.status === "reviewed" ? "Reviewed" : "Awaiting review"}
                    </Badge>
                  </div>
                  <p className="mt-3 whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-200">
                    {r.content}
                  </p>
                  <ReviewBox report={r} onReviewed={invalidate} />
                </Card>
              </li>
            ))}
          </ul>
        )}
      </div>
    </DashboardShell>
  );
}

export default AdminReportsPage;
