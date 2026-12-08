import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Gauge, ScrollText, Settings2 } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { Paged, PlatformAgency, PlatformSettings, UsageSnapshot } from "@/lib/types";
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";

function statusBadge(status: PlatformAgency["status"]) {
  switch (status) {
    case "active":
      return <Badge variant="success">active</Badge>;
    case "pending":
      return <Badge variant="warning">pending</Badge>;
    case "suspended":
      return <Badge variant="danger">suspended</Badge>;
    default:
      return <Badge variant="neutral">{status}</Badge>;
  }
}

function AgenciesPanel() {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ["platform-agencies"],
    queryFn: () => api<Paged<PlatformAgency>>("/platform/agencies?limit=50")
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

  return (
    <Card>
      <div className="flex items-center gap-2">
        <Building2 className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
        <CardTitle>Agencies</CardTitle>
      </div>
      <CardDescription>
        Metadata and counts only — private client content is never exposed here.
      </CardDescription>
      {error && (
        <Alert variant="error" className="mt-4">
          {error}
        </Alert>
      )}
      <div className="mt-4">
        {q.isLoading ? (
          <LoadingBlock label="Loading agencies…" />
        ) : q.isError ? (
          <PageError message="Could not load agencies." onRetry={() => void q.refetch()} />
        ) : (q.data?.items.length ?? 0) === 0 ? (
          <p className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700">
            No agencies have signed up yet.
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
                {q.data!.items.map((a) => (
                  <tr key={a.id} className="border-b border-slate-100 dark:border-slate-800/70">
                    <td className="py-3 pr-3 font-medium text-slate-800 dark:text-slate-200">
                      {a.name}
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
  );
}

function SettingsPanel() {
  const queryClient = useQueryClient();
  const [saved, setSaved] = useState(false);

  const q = useQuery({
    queryKey: ["platform-settings"],
    queryFn: () => api<PlatformSettings>("/platform/settings")
  });

  const patch = useMutation({
    mutationFn: (body: Partial<PlatformSettings>) =>
      api<PlatformSettings>("/platform/settings", { method: "PATCH", body }),
    onSuccess: () => {
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
      void queryClient.invalidateQueries({ queryKey: ["platform-settings"] });
    }
  });

  if (q.isLoading) return <LoadingBlock label="Loading settings…" />;
  if (q.isError || !q.data)
    return <PageError message="Could not load platform settings." onRetry={() => void q.refetch()} />;

  const s = q.data;

  function toggle(key: "manualAgencyApproval" | "signupsEnabled" | "maintenanceBannerEnabled") {
    setSaved(false);
    patch.mutate({ [key]: !s[key] } as Partial<PlatformSettings>);
  }

  return (
    <Card>
      <div className="flex items-center gap-2">
        <Settings2 className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
        <CardTitle>Platform settings</CardTitle>
      </div>
      {saved && (
        <Alert variant="success" className="mt-3">
          Saved.
        </Alert>
      )}
      {patch.isError && (
        <Alert variant="error" className="mt-3">
          Could not save changes.
        </Alert>
      )}
      <ul className="mt-4 space-y-4">
        {[
          {
            key: "manualAgencyApproval" as const,
            title: "Manual agency approval",
            desc: "New agencies start as pending until you approve them."
          },
          {
            key: "signupsEnabled" as const,
            title: "Allow new signups",
            desc: "Turn off to close registration temporarily."
          },
          {
            key: "maintenanceBannerEnabled" as const,
            title: "Maintenance banner",
            desc: "Show a banner inside every agency dashboard."
          }
        ].map((row) => (
          <li key={row.key} className="flex items-start justify-between gap-4">
            <div>
              <p className="text-sm font-medium text-slate-800 dark:text-slate-200">{row.title}</p>
              <p className="text-xs text-slate-500">{row.desc}</p>
            </div>
            <button
              role="switch"
              aria-checked={s[row.key]}
              aria-label={row.title}
              onClick={() => toggle(row.key)}
              disabled={patch.isPending}
              className={`relative h-6 w-11 shrink-0 rounded-full transition-colors focus-ring ${
                s[row.key] ? "bg-brand-600" : "bg-slate-300 dark:bg-slate-700"
              }`}
            >
              <span
                className={`absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all ${
                  s[row.key] ? "left-[22px]" : "left-0.5"
                }`}
              />
            </button>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function UsagePanel() {
  const date = new Date().toISOString().slice(0, 10);
  const q = useQuery({
    queryKey: ["platform-usage", date],
    queryFn: () => api<UsageSnapshot>(`/platform/usage?date=${date}`)
  });

  return (
    <Card>
      <div className="flex items-center gap-2">
        <Gauge className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
        <CardTitle>Free-plan usage</CardTitle>
      </div>
      <CardDescription>Estimated daily Firestore reads/writes across all agencies.</CardDescription>
      <div className="mt-4">
        {q.isLoading ? (
          <LoadingBlock label="Loading usage…" />
        ) : q.isError ? (
          <PageError message="Could not load usage." onRetry={() => void q.refetch()} />
        ) : !q.data?.hasData ? (
          <p className="rounded-lg border border-dashed border-slate-300 p-5 text-center text-sm text-slate-500 dark:border-slate-700">
            No usage counters recorded yet for {formatDate(date)}. Counters start appearing once
            live traffic is recorded.
          </p>
        ) : (
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {[
              ["Est. reads/day", q.data.estimatedReads],
              ["Est. writes/day", q.data.estimatedWrites],
              ["API requests", q.data.apiRequests],
              ["Active agencies", q.data.activeAgencies]
            ].map(([label, value]) => (
              <div key={String(label)}>
                <dt className="text-xs uppercase tracking-wide text-slate-500">{label}</dt>
                <dd className="text-xl font-bold text-slate-900 dark:text-slate-100">
                  {Number(value).toLocaleString()}
                </dd>
              </div>
            ))}
          </dl>
        )}
      </div>
    </Card>
  );
}

function AuditPanel() {
  const q = useQuery({
    queryKey: ["platform-audit"],
    queryFn: () =>
      api<Paged<{ id: string; action: string; actorUid: string; createdAt: string | null; targetType: string }>>(
        "/platform/audit-logs?limit=15"
      )
  });

  return (
    <Card>
      <div className="flex items-center gap-2">
        <ScrollText className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
        <CardTitle>Platform audit log</CardTitle>
      </div>
      <CardDescription>Append-only record of operator actions.</CardDescription>
      <div className="mt-4">
        {q.isLoading ? (
          <LoadingBlock label="Loading audit log…" />
        ) : q.isError ? (
          <PageError message="Could not load audit log." onRetry={() => void q.refetch()} />
        ) : (q.data?.items.length ?? 0) === 0 ? (
          <p className="text-sm text-slate-500">No audit entries yet.</p>
        ) : (
          <ul className="divide-y divide-slate-100 text-sm dark:divide-slate-800">
            {q.data!.items.map((e) => (
              <li key={e.id} className="flex items-center justify-between gap-3 py-2.5">
                <span className="font-mono text-xs text-slate-700 dark:text-slate-300">{e.action}</span>
                <span className="text-xs text-slate-500">
                  {e.targetType} · {formatDate(e.createdAt)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}

export default function SuperAdminHome() {
  const { me } = useAuth();
  return (
    <DashboardShell workspaceLabel="Nuavantra Tech platform">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Platform overview</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Signed in as {me?.user.email} · superAdmin{me?.mfaEnabled ? " · TOTP active" : ""}
        </p>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="lg:col-span-2">
          <AgenciesPanel />
        </div>
        <SettingsPanel />
        <UsagePanel />
        <div className="lg:col-span-2">
          <AuditPanel />
        </div>
      </div>
    </DashboardShell>
  );
}
