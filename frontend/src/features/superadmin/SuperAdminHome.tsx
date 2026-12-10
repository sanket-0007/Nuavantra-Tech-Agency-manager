import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Building2,
  Gauge,
  ScrollText,
  KanbanSquare,
  TriangleAlert,
  UserRound,
  Users
} from "lucide-react";
import { Link } from "react-router-dom";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/utils";
import { ROUTES } from "@/lib/routes";
import type { Paged, PlatformAgency, PlatformDashboard } from "@/lib/types";
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";
import { SuperAdminNav } from "@/components/shell/SuperAdminNav";
import { statusBadge } from "./AgenciesPage";

function StatTile({
  label,
  value,
  hint,
  icon: Icon
}: {
  label: string;
  value: number | string;
  hint?: string;
  icon: typeof Users;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center gap-2 text-xs uppercase tracking-wide text-slate-500">
        <Icon className="h-3.5 w-3.5" aria-hidden />
        {label}
      </div>
      <p className="mt-1.5 text-2xl font-bold text-slate-900 dark:text-slate-100">
        {typeof value === "number" ? value.toLocaleString() : value}
      </p>
      {hint && <p className="mt-0.5 text-xs text-slate-400">{hint}</p>}
    </div>
  );
}

function SignupChart({ buckets }: { buckets: { weekOf: string; count: number }[] }) {
  const max = Math.max(1, ...buckets.map((b) => b.count));
  return (
    <div>
      <div className="flex h-28 items-end gap-1.5" role="img" aria-label="Agency signups per week">
        {buckets.map((b) => (
          <div key={b.weekOf} className="flex flex-1 flex-col items-center gap-1">
            <span className="text-[10px] text-slate-500">{b.count || ""}</span>
            <div
              className="w-full rounded-t bg-brand-500/80 dark:bg-brand-400/80"
              style={{ height: `${Math.max(4, (b.count / max) * 72)}px` }}
              title={`${b.weekOf}: ${b.count}`}
            />
            <span className="text-[9px] text-slate-400">
              {b.weekOf.slice(5)}
            </span>
          </div>
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-400">Agency signups, last 8 weeks (Monday buckets)</p>
    </div>
  );
}

function DashboardPanel() {
  const q = useQuery({
    queryKey: ["platform-dashboard"],
    queryFn: () => api<PlatformDashboard>("/platform/dashboard")
  });

  if (q.isLoading) return <LoadingBlock label="Loading platform dashboard…" />;
  if (q.isError || !q.data)
    return <PageError message="Could not load the dashboard." onRetry={() => void q.refetch()} />;

  const d = q.data;
  const readsPct = d.usage?.hasData && d.freePlanLimits.readsPerDay
    ? Math.floor((d.usage.estimatedReads * 100) / d.freePlanLimits.readsPerDay)
    : null;
  const writesPct = d.usage?.hasData && d.freePlanLimits.writesPerDay
    ? Math.floor((d.usage.estimatedWrites * 100) / d.freePlanLimits.writesPerDay)
    : null;

  return (
    <Card>
      <div className="flex items-center gap-2">
        <Gauge className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
        <CardTitle>Platform dashboard</CardTitle>
      </div>
      <CardDescription>
        Counts and usage only — never an agency&apos;s private client content.
        {d.generatedAt ? ` Generated ${formatDateTime(d.generatedAt)}.` : ""}
      </CardDescription>

      {d.usageWarnings.length > 0 && (
        <div className="mt-4 space-y-2">
          {d.usageWarnings.map((w) => (
            <Alert
              key={w.code}
              variant={w.level === "critical" ? "error" : "info"}
              role="alert"
            >
              <span className="flex items-center gap-2">
                <TriangleAlert className="h-4 w-4" aria-hidden />
                {w.message}
              </span>
            </Alert>
          ))}
        </div>
      )}

      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <StatTile
          label="Active agencies"
          value={d.agencies.active}
          hint={`${d.agencies.total} total`}
          icon={Building2}
        />
        <StatTile label="Pending" value={d.agencies.pending} hint="awaiting approval" icon={AlertTriangle} />
        <StatTile label="Suspended" value={d.agencies.suspended} icon={Building2} />
        <StatTile
          label="Users"
          value={d.users.total}
          hint={`${d.users.disabled} disabled`}
          icon={Users}
        />
        <StatTile label="Clients" value={d.clientsTotal} hint="across agencies" icon={UserRound} />
        <StatTile label="Tasks" value={d.tasksTotal} icon={KanbanSquare} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-300">
            Signups per week
          </h3>
          <div className="mt-3">
            <SignupChart buckets={d.signupsPerWeek} />
          </div>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-300">
            Free-plan Firestore usage (today, estimated)
          </h3>
          {d.usage && d.usage.hasData ? (
            <dl className="mt-3 grid grid-cols-2 gap-3">
              <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/60">
                <dt className="text-xs text-slate-500">Reads/day</dt>
                <dd className="text-lg font-bold text-slate-900 dark:text-slate-100">
                  {d.usage.estimatedReads.toLocaleString()}
                  <span className="text-xs font-normal text-slate-400">
                    {" "}
                    / {d.freePlanLimits.readsPerDay?.toLocaleString()}
                  </span>
                </dd>
                {readsPct !== null && (
                  <div className="mt-1.5 h-1.5 rounded-full bg-slate-200 dark:bg-slate-700">
                    <div
                      className={`h-1.5 rounded-full ${readsPct >= 100 ? "bg-red-500" : readsPct >= 80 ? "bg-amber-500" : "bg-emerald-500"}`}
                      style={{ width: `${Math.min(100, readsPct)}%` }}
                    />
                  </div>
                )}
              </div>
              <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/60">
                <dt className="text-xs text-slate-500">Writes/day</dt>
                <dd className="text-lg font-bold text-slate-900 dark:text-slate-100">
                  {d.usage.estimatedWrites.toLocaleString()}
                  <span className="text-xs font-normal text-slate-400">
                    {" "}
                    / {d.freePlanLimits.writesPerDay?.toLocaleString()}
                  </span>
                </dd>
                {writesPct !== null && (
                  <div className="mt-1.5 h-1.5 rounded-full bg-slate-200 dark:bg-slate-700">
                    <div
                      className={`h-1.5 rounded-full ${writesPct >= 100 ? "bg-red-500" : writesPct >= 80 ? "bg-amber-500" : "bg-emerald-500"}`}
                      style={{ width: `${Math.min(100, writesPct)}%` }}
                    />
                  </div>
                )}
              </div>
              <div className="col-span-2 text-xs text-slate-400">
                {d.usage.apiRequests.toLocaleString()} API requests recorded · counters are
                estimates from our own request log, refreshed every minute.
              </div>
            </dl>
          ) : (
            <p className="mt-3 rounded-lg border border-dashed border-slate-300 p-5 text-center text-sm text-slate-500 dark:border-slate-700">
              No usage recorded today yet — counters appear once live traffic is recorded.
            </p>
          )}
        </div>
      </div>
    </Card>
  );
}

function PendingPanel() {
  const queryClient = useQueryClient();
  const q = useQuery({
    queryKey: ["platform-agencies", "pending-preview"],
    queryFn: () => api<Paged<PlatformAgency>>("/platform/agencies?status=pending&limit=5")
  });
  const approve = useMutation({
    mutationFn: (id: string) =>
      api<PlatformAgency>(`/platform/agencies/${id}/approve`, { method: "POST", body: {} }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["platform-agencies"] });
      void queryClient.invalidateQueries({ queryKey: ["platform-dashboard"] });
    }
  });

  return (
    <Card>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Building2 className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
          <CardTitle>Pending approvals</CardTitle>
        </div>
        <Link
          to={ROUTES.superAdminAgencies}
          className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
        >
          All agencies →
        </Link>
      </div>
      <div className="mt-4">
        {q.isLoading ? (
          <LoadingBlock label="Loading pending agencies…" />
        ) : q.isError ? (
          <PageError message="Could not load pending agencies." onRetry={() => void q.refetch()} />
        ) : (q.data?.items.length ?? 0) === 0 ? (
          <p className="rounded-lg border border-dashed border-slate-300 p-5 text-center text-sm text-slate-500 dark:border-slate-700">
            Nothing waiting for approval 🎉
          </p>
        ) : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {q.data!.items.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="flex items-center gap-2 text-sm font-medium text-slate-800 dark:text-slate-200">
                    <Link
                      to={`${ROUTES.superAdminAgencies}/${a.id}`}
                      className="hover:text-brand-700 hover:underline dark:hover:text-brand-300"
                    >
                      {a.name}
                    </Link>
                    {statusBadge(a.status)}
                  </p>
                  <p className="text-xs text-slate-500">
                    {a.ownerEmail || a.ownerId} · signed up {formatDate(a.createdAt)}
                  </p>
                </div>
                <Button
                  size="sm"
                  disabled={approve.isPending}
                  onClick={() => approve.mutate(a.id)}
                >
                  Approve
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}

function AuditPreview() {
  const q = useQuery({
    queryKey: ["platform-audit", "preview"],
    queryFn: () =>
      api<
        Paged<{ id: string; action: string; actorUid: string; createdAt: string | null; targetType: string }>
      >("/platform/audit-logs?limit=8")
  });

  return (
    <Card>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ScrollText className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
          <CardTitle>Recent operator actions</CardTitle>
        </div>
        <Link
          to={ROUTES.superAdminAudit}
          className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
        >
          Full audit log →
        </Link>
      </div>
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
                <span className="font-mono text-xs text-slate-700 dark:text-slate-300">
                  {e.action}
                </span>
                <span className="text-xs text-slate-500">
                  {e.targetType} · {formatDateTime(e.createdAt)}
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
      <SuperAdminNav />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Platform overview</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Signed in as {me?.user.email} · superAdmin
            {me?.mfaEnabled ? (
              <Badge variant="success" className="ml-2">
                TOTP active
              </Badge>
            ) : null}
          </p>
        </div>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="lg:col-span-2">
          <DashboardPanel />
        </div>
        <PendingPanel />
        <AuditPreview />
      </div>
    </DashboardShell>
  );
}
