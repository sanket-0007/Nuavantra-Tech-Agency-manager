import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Search } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import { ROUTES } from "@/lib/routes";
import type { Paged, PlatformAgency } from "@/lib/types";
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";
import { SuperAdminNav } from "@/components/shell/SuperAdminNav";

export function statusBadge(status: PlatformAgency["status"]) {
  switch (status) {
    case "active":
      return <Badge variant="success">active</Badge>;
    case "pending":
      return <Badge variant="warning">pending</Badge>;
    case "suspended":
      return <Badge variant="danger">suspended</Badge>;
    case "deleted":
      return <Badge variant="neutral">deleted</Badge>;
    default:
      return <Badge variant="neutral">{status}</Badge>;
  }
}

const STATUSES = ["", "active", "pending", "suspended", "deleted"] as const;

export default function AgenciesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const q = params.get("q") || "";
  const status = params.get("status") || "";
  const [searchDraft, setSearchDraft] = useState(q);
  const [error, setError] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["platform-agencies", q, status],
    queryFn: () => {
      const search = new URLSearchParams();
      if (q) search.set("q", q);
      if (status) search.set("status", status);
      search.set("limit", "50");
      return api<Paged<PlatformAgency>>(`/platform/agencies?${search.toString()}`);
    }
  });

  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "approve" | "suspend" | "reactivate" }) =>
      api<PlatformAgency>(`/platform/agencies/${id}/${action}`, {
        method: "POST",
        body: action === "suspend" ? { reason: "Suspended from platform panel" } : {}
      }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["platform-agencies"] });
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Action failed.")
  });

  function applyFilters(next: { q?: string; status?: string }) {
    const p = new URLSearchParams();
    const nq = next.q !== undefined ? next.q : q;
    const ns = next.status !== undefined ? next.status : status;
    if (nq) p.set("q", nq);
    if (ns) p.set("status", ns);
    setParams(p, { replace: true });
  }

  return (
    <DashboardShell workspaceLabel="Nuavantra Tech platform">
      <SuperAdminNav />
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Agencies</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Counts and metadata only — private client content is never exposed here.
        </p>
      </div>

      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <form
            className="min-w-[220px] flex-1"
            onSubmit={(e) => {
              e.preventDefault();
              applyFilters({ q: searchDraft.trim() });
            }}
          >
            <Label htmlFor="agency-search">Search</Label>
            <div className="mt-1 flex gap-2">
              <Input
                id="agency-search"
                data-testid="agency-search"
                value={searchDraft}
                onChange={(e) => setSearchDraft(e.target.value)}
                placeholder="Name, owner email or ID"
              />
              <Button type="submit" variant="secondary" size="sm" aria-label="Search agencies">
                <Search className="h-4 w-4" aria-hidden />
              </Button>
            </div>
          </form>
          <div>
            <Label htmlFor="agency-status">Status</Label>
            <select
              id="agency-status"
              data-testid="agency-status"
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
              value={status}
              onChange={(e) => applyFilters({ status: e.target.value })}
            >
              {STATUSES.map((s) => (
                <option key={s || "all"} value={s}>
                  {s === "" ? "All statuses" : s}
                </option>
              ))}
            </select>
          </div>
        </div>

        {error && (
          <Alert variant="error" className="mt-4">
            {error}
          </Alert>
        )}

        <div className="mt-4">
          {list.isLoading ? (
            <LoadingBlock label="Loading agencies…" />
          ) : list.isError ? (
            <PageError message="Could not load agencies." onRetry={() => void list.refetch()} />
          ) : (list.data?.items.length ?? 0) === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700">
              No agencies match these filters.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500 dark:border-slate-800">
                    <th className="py-2 pr-3">Agency</th>
                    <th className="py-2 pr-3">Owner</th>
                    <th className="py-2 pr-3">Team</th>
                    <th className="py-2 pr-3">Clients</th>
                    <th className="py-2 pr-3">Created</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {list.data!.items.map((a) => (
                    <tr key={a.id} className="border-b border-slate-100 dark:border-slate-800/70">
                      <td className="py-3 pr-3">
                        <button
                          className="font-medium text-brand-700 underline-offset-2 hover:underline dark:text-brand-300"
                          onClick={() => navigate(`${ROUTES.superAdminAgencies}/${a.id}`)}
                        >
                          {a.name}
                        </button>
                        <span className="ml-2 font-mono text-[10px] text-slate-400">{a.id}</span>
                      </td>
                      <td className="py-3 pr-3 text-slate-500">{a.ownerEmail || a.ownerId}</td>
                      <td className="py-3 pr-3">{a.employeeCount}</td>
                      <td className="py-3 pr-3">{a.clientCount}</td>
                      <td className="py-3 pr-3 text-slate-500">{formatDate(a.createdAt)}</td>
                      <td className="py-3 pr-3">{statusBadge(a.status)}</td>
                      <td className="py-3 pr-3 text-right">
                        <div className="flex justify-end gap-1.5">
                          {a.status === "pending" && (
                            <Button
                              size="sm"
                              onClick={() => act.mutate({ id: a.id, action: "approve" })}
                              disabled={act.isPending}
                            >
                              Approve
                            </Button>
                          )}
                          {a.status === "active" && (
                            <Button
                              size="sm"
                              variant="danger"
                              onClick={() => act.mutate({ id: a.id, action: "suspend" })}
                              disabled={act.isPending}
                            >
                              Suspend
                            </Button>
                          )}
                          {a.status === "suspended" && (
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => act.mutate({ id: a.id, action: "reactivate" })}
                              disabled={act.isPending}
                            >
                              Reactivate
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </Card>

      <p className="mt-4 flex items-center gap-2 text-xs text-slate-400">
        <Building2 className="h-3.5 w-3.5" aria-hidden />
        Open an agency for limits, internal notes and soft delete.
      </p>
    </DashboardShell>
  );
}
