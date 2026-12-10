import { useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { History, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";
import { SuperAdminNav } from "@/components/shell/SuperAdminNav";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { Paged } from "@/lib/types";

interface PlatformAuditEntry {
  id: string;
  action: string;
  actorUid?: string | null;
  targetType?: string | null;
  targetId?: string | null;
  agencyId?: string | null;
  createdAt?: string | null;
}

const QUICK_ACTIONS = [
  "",
  "agency.approved",
  "agency.suspended",
  "agency.reactivated",
  "agency.deleted",
  "user.disabled",
  "user.enabled",
  "announcement.created",
  "announcement.updated",
  "announcement.deleted",
  "settings.updated"
] as const;

function actionTone(action: string): string {
  if (action.includes("deleted")) {
    return "bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300";
  }
  if (action.includes("approved") || action.includes("reactivated") || action.includes("enabled")) {
    return "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300";
  }
  if (action.includes("suspended") || action.includes("disabled")) {
    return "bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-300";
  }
  return "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300";
}

export default function PlatformAuditPage() {
  const [actionFilter, setActionFilter] = useState("");

  const q = useInfiniteQuery({
    queryKey: ["platform-audit", actionFilter],
    queryFn: ({ pageParam }) => {
      const search = new URLSearchParams({ limit: "50" });
      if (actionFilter) search.set("action", actionFilter);
      if (pageParam) search.set("cursor", pageParam);
      return api<Paged<PlatformAuditEntry>>(`/platform/audit-logs?${search.toString()}`);
    },
    initialPageParam: "",
    getNextPageParam: (last) => last.nextCursor || undefined
  });

  const pages = q.data?.pages ?? [];
  const items = pages.flatMap((p) => p.items);

  return (
    <DashboardShell workspaceLabel="Nuavantra Tech platform">
      <SuperAdminNav />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Platform audit log</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Append-only record of every operator action on the platform.
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => void q.refetch()}
          aria-label="Refresh audit log"
        >
          <RefreshCw className="h-4 w-4" aria-hidden /> Refresh
        </Button>
      </div>

      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <Label htmlFor="audit-action">Action</Label>
            <select
              id="audit-action"
              data-testid="audit-action"
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
            >
              {QUICK_ACTIONS.map((a) => (
                <option key={a || "all"} value={a}>
                  {a === "" ? "All actions" : a}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="mt-4">
          {q.isLoading ? (
            <LoadingBlock label="Loading audit log…" />
          ) : q.isError ? (
            <PageError message="Could not load audit log." onRetry={() => void q.refetch()} />
          ) : items.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700">
              No audit entries match this filter.
            </p>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500 dark:border-slate-800">
                      <th className="py-2 pr-3">Action</th>
                      <th className="py-2 pr-3">Actor</th>
                      <th className="py-2 pr-3">Target</th>
                      <th className="py-2 pr-3">When</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((e) => (
                      <tr key={e.id} className="border-b border-slate-100 dark:border-slate-800/70">
                        <td className="py-2.5 pr-3">
                          <span
                            className={`inline-flex rounded-full px-2.5 py-0.5 font-mono text-xs ${actionTone(e.action)}`}
                          >
                            {e.action}
                          </span>
                        </td>
                        <td className="py-2.5 pr-3 font-mono text-xs text-slate-500">
                          {e.actorUid || "—"}
                        </td>
                        <td className="py-2.5 pr-3 text-xs text-slate-500">
                          {e.targetType || "—"}
                          {e.targetId ? ` · ${e.targetId}` : ""}
                          {e.agencyId ? (
                            <Badge variant="neutral" className="ml-1.5">
                              {e.agencyId}
                            </Badge>
                          ) : null}
                        </td>
                        <td className="py-2.5 pr-3 text-xs text-slate-500">
                          {formatDateTime(e.createdAt)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {q.hasNextPage && (
                <div className="mt-4 text-center">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={q.isFetchingNextPage}
                    onClick={() => void q.fetchNextPage()}
                  >
                    {q.isFetchingNextPage ? "Loading…" : "Load more"}
                  </Button>
                </div>
              )}
            </>
          )}
        </div>
        <CardDescription className="mt-4">
          Entries are written by the backend only — this viewer is read-only.
        </CardDescription>
      </Card>
      <p className="mt-4 flex items-center gap-2 text-xs text-slate-400">
        <History className="h-3.5 w-3.5" aria-hidden />
        Retention follows your Firestore backup policy.
      </p>
    </DashboardShell>
  );
}
