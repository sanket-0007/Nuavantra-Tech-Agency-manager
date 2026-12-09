/**
 * Audit log viewer (§17.6) — owner browses the agency's append-only
 * activity trail: filter by action and team member, cursor pagination,
 * mobile-friendly rows. The trail is written only by the backend; this
 * page is read-only by design.
 */
import { useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { History, RefreshCw } from "lucide-react";
import { AdminNav } from "@/components/shell/AdminNav";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { api, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { ActivityLogEntry, Paged } from "@/lib/types";

interface EmployeeLite {
  id: string;
  name?: string | null;
  email?: string;
}

/** Common actions seen in the trail — plus free text below the select. */
const QUICK_ACTIONS = [
  "",
  "task.created",
  "task.updated",
  "client.created",
  "client.updated",
  "report.reviewed",
  "report.plan_saved",
  "invoice.created",
  "invoice.paid",
  "retainer.changed",
  "metrics.imported"
] as const;

function actionTone(action: string): string {
  if (action.includes("deleted") || action.includes("overdue")) {
    return "bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300";
  }
  if (action.includes("paid") || action.includes("approved")) {
    return "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300";
  }
  if (action.includes("created")) {
    return "bg-brand-50 text-brand-700 dark:bg-brand-950/50 dark:text-brand-300";
  }
  return "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300";
}

export function AuditLogPage() {
  const [actionFilter, setActionFilter] = useState("");
  const [actorFilter, setActorFilter] = useState("");
  const [customAction, setCustomAction] = useState("");

  const employeesQ = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<Paged<EmployeeLite>>("/employees?limit=100"),
    staleTime: 60_000
  });

  const effectiveAction = customAction.trim() || actionFilter;

  const logsQ = useInfiniteQuery({
    queryKey: ["activity-logs", effectiveAction, actorFilter],
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams();
      if (effectiveAction) params.set("action", effectiveAction);
      if (actorFilter) params.set("actorUid", actorFilter);
      params.set("limit", "25");
      if (pageParam) params.set("cursor", pageParam);
      return api<Paged<ActivityLogEntry>>(`/activity-logs?${params.toString()}`);
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined
  });

  const nameOf = (uid?: string): string => {
    if (!uid) return "system";
    const emp = employeesQ.data?.items.find((e) => e.id === uid);
    return emp?.name || emp?.email || uid;
  };

  const rows = logsQ.data?.pages.flatMap((p) => p.items) ?? [];

  const detailSummary = (entry: ActivityLogEntry): string => {
    const parts: string[] = [];
    if (entry.entityType) parts.push(entry.entityType);
    if (entry.entityId) parts.push(String(entry.entityId));
    return parts.join(" · ");
  };

  return (
    <DashboardShell workspaceLabel="Audit">
      <AdminNav />
      <div className="mx-auto w-full max-w-4xl space-y-5 px-4 pb-16 sm:px-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold text-slate-800 dark:text-slate-100">
              Activity log
            </h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Append-only record of everything that happened in this agency — nothing here can
              be edited or deleted.
            </p>
          </div>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => void logsQ.refetch()}
            disabled={logsQ.isFetching}
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${logsQ.isFetching ? "animate-spin" : ""}`}
            />{" "}
            Refresh
          </Button>
        </div>

        {/* filters */}
        <Card data-testid="audit-filters">
          <div className="pb-3">
            <CardTitle className="text-sm">Filters</CardTitle>
            <CardDescription>Filter by action type or team member.</CardDescription>
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[180px]">
              <label
                htmlFor="audit-action"
                className="block text-xs font-medium uppercase tracking-wide text-slate-500"
              >
                Action
              </label>
              <select
                id="audit-action"
                data-testid="audit-action"
                value={actionFilter}
                onChange={(e) => {
                  setActionFilter(e.target.value);
                  setCustomAction("");
                }}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                {QUICK_ACTIONS.map((a) => (
                  <option key={a} value={a}>
                    {a || "All actions"}
                  </option>
                ))}
              </select>
            </div>
            <div className="min-w-[160px]">
              <label
                htmlFor="audit-action-text"
                className="block text-xs font-medium uppercase tracking-wide text-slate-500"
              >
                Or type an action
              </label>
              <input
                id="audit-action-text"
                data-testid="audit-action-text"
                value={customAction}
                onChange={(e) => {
                  setCustomAction(e.target.value);
                  setActionFilter("");
                }}
                placeholder="e.g. approval.requested"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div className="min-w-[170px]">
              <label
                htmlFor="audit-actor"
                className="block text-xs font-medium uppercase tracking-wide text-slate-500"
              >
                Team member
              </label>
              <select
                id="audit-actor"
                data-testid="audit-actor"
                value={actorFilter}
                onChange={(e) => setActorFilter(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="">Everyone</option>
                {(employeesQ.data?.items ?? []).map((emp) => (
                  <option key={emp.id} value={emp.id}>
                    {emp.name || emp.email || emp.id}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </Card>

        {logsQ.isLoading ? (
          <LoadingBlock label="Loading activity…" />
        ) : logsQ.isError ? (
          <PageError
            message={
              logsQ.error instanceof ApiError
                ? `Couldn't load the activity log: ${logsQ.error.message}`
                : "Couldn't load the activity log — unknown error."
            }
            onRetry={() => void logsQ.refetch()}
          />
        ) : rows.length === 0 ? (
          <Card className="p-8 text-center" data-testid="audit-empty">
            <History className="mx-auto h-8 w-8 text-slate-300" aria-hidden />
            <p className="mt-2 text-sm text-slate-500">
              No activity matches these filters yet.
            </p>
          </Card>
        ) : (
          <ul className="space-y-2" data-testid="audit-list">
            {rows.map((entry) => (
              <li
                key={entry.id}
                className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-950"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="neutral" className={actionTone(entry.action)}>
                      {entry.action}
                    </Badge>
                    <span className="text-sm font-medium text-slate-700 dark:text-slate-300">
                      {nameOf(entry.actorUid)}
                    </span>
                  </div>
                  <time
                    className="text-xs text-slate-500"
                    dateTime={entry.createdAt}
                    title={entry.createdAt}
                  >
                    {formatDateTime(entry.createdAt)}
                  </time>
                </div>
                {detailSummary(entry) && (
                  <p className="mt-1.5 text-xs text-slate-500">{detailSummary(entry)}</p>
                )}
                <details className="mt-1.5">
                  <summary className="cursor-pointer select-none text-xs text-slate-400 hover:text-slate-600 dark:hover:text-slate-300">
                    Details
                  </summary>
                  <pre className="mt-1.5 overflow-x-auto rounded-lg bg-slate-50 p-2 text-[11px] leading-relaxed text-slate-600 dark:bg-slate-900 dark:text-slate-300">
                    {JSON.stringify(entry, null, 2)}
                  </pre>
                </details>
              </li>
            ))}
          </ul>
        )}

        {logsQ.hasNextPage && (
          <div className="flex justify-center print:hidden">
            <Button
              variant="secondary"
              onClick={() => void logsQ.fetchNextPage()}
              disabled={logsQ.isFetchingNextPage}
              data-testid="audit-load-more"
            >
              {logsQ.isFetchingNextPage ? "Loading…" : "Load older activity"}
            </Button>
          </div>
        )}
      </div>
    </DashboardShell>
  );
}

export default AuditLogPage;
