import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  CircleDollarSign,
  Clock3,
  Gauge,
  Radio,
  RefreshCw,
  Users
} from "lucide-react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { ROUTES } from "@/lib/routes";
import type { AdminOverview } from "@/lib/types";
import { Link } from "react-router-dom";

function fmtNum(value: number | null | undefined): string {
  if (value == null) return "—";
  if (Math.abs(value) >= 1000) return value.toLocaleString(undefined, { maximumFractionDigits: 0 });
  return String(Math.round(value * 100) / 100);
}

function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "—";
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return "—";
  const mins = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

function KpiTile({
  label,
  value,
  hint,
  danger
}: {
  label: string;
  value: string | number;
  hint?: string;
  danger?: boolean;
}) {
  const testId = `kpi-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <div
      className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-950"
      data-testid={testId}
    >
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p
        className={`mt-1 text-2xl font-bold tabular-nums ${danger && Number(value) > 0 ? "text-rose-600 dark:text-rose-400" : "text-slate-900 dark:text-white"}`}
      >
        {value}
      </p>
      {hint && <p className="mt-0.5 truncate text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

function BarList<T>({
  rows,
  rowKey,
  emptyLabel,
  valueOf,
  labelOf,
  testId
}: {
  rows: T[];
  rowKey: (row: T) => string;
  emptyLabel: string;
  valueOf: (row: T) => number;
  labelOf: (row: T) => string;
  testId: string;
}) {
  if (rows.length === 0) {
    return (
      <p className="py-6 text-center text-sm text-slate-500" data-testid={`${testId}-empty`}>
        {emptyLabel}
      </p>
    );
  }
  const max = Math.max(...rows.map(valueOf), 1);
  return (
    <ul className="space-y-2.5" data-testid={testId}>
      {rows.map((row) => (
        <li key={rowKey(row)}>
          <div className="flex items-baseline justify-between gap-2 text-sm">
            <span className="truncate text-slate-700 dark:text-slate-300">{labelOf(row)}</span>
            <span className="shrink-0 font-semibold tabular-nums text-slate-900 dark:text-white">
              {valueOf(row)}
            </span>
          </div>
          <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
            <div
              className="h-full rounded-full bg-brand-500"
              style={{ width: `${Math.round((valueOf(row) / max) * 100)}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

function monthLabel(month: string | null): string {
  if (!month) return "";
  const [, m] = month.split("-");
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const idx = Number(m) - 1;
  return names[idx] ?? month;
}

function AlertsPanel({ data }: { data: AdminOverview }) {
  const a = data.alerts;
  const sections: { title: string; count: number; to?: string; items: string[] }[] = [
    {
      title: "Overdue tasks",
      count: a.overdueTasks.length,
      to: ROUTES.adminTasks,
      items: a.overdueTasks.slice(0, 5).map((t) => `${t.title} (due ${t.dueDate ?? "—"})`)
    },
    {
      title: "Approvals waiting > 48h",
      count: a.staleApprovals.length,
      to: ROUTES.adminApprovals,
      items: a.staleApprovals.slice(0, 5).map((s) => `${s.title} — ${s.daysWaiting}d`)
    },
    {
      title: "Idle teammates",
      count: a.idleEmployees.length,
      items: a.idleEmployees
        .slice(0, 5)
        .map((e) => `${e.name} — ${e.state}, last seen ${timeAgo(e.updatedAt)}`)
    },
    {
      title: "Clients with no activity",
      count: a.inactiveClients.length,
      to: ROUTES.adminClients,
      items: a.inactiveClients.slice(0, 5).map((c) => c.name)
    },
    {
      title: "Missing daily reports today",
      count: a.missingReports.length,
      items: a.missingReports.slice(0, 5).map((m) => m.name)
    }
  ];
  const active = sections.filter((s) => s.count > 0);

  if (active.length === 0) {
    return (
      <Card data-testid="alerts-all-clear">
        <div className="flex items-center gap-2">
          <CheckCircle2 className="h-5 w-5 text-emerald-600" aria-hidden />
          <CardTitle>All clear</CardTitle>
        </div>
        <CardDescription>No overdue work, stale approvals or missing reports right now.</CardDescription>
      </Card>
    );
  }

  return (
    <Card data-testid="alerts-panel">
      <div className="flex items-center gap-2">
        <AlertTriangle className="h-5 w-5 text-amber-500" aria-hidden />
        <CardTitle>Needs attention</CardTitle>
      </div>
      <ul className="mt-3 space-y-3">
        {active.map((s) => (
          <li key={s.title} className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="flex items-center justify-between gap-2">
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                {s.to ? (
                  <Link to={s.to} className="hover:text-brand-700 dark:hover:text-brand-300">
                    {s.title}
                  </Link>
                ) : (
                  s.title
                )}
              </p>
              <Badge variant={s.title.startsWith("Overdue") ? "danger" : "warning"}>
                {s.count}
              </Badge>
            </div>
            <ul className="mt-1.5 space-y-1">
              {s.items.map((item) => (
                <li key={item} className="truncate text-xs text-slate-500">
                  • {item}
                </li>
              ))}
              {s.count > s.items.length && (
                <li className="text-xs text-slate-400">+{s.count - s.items.length} more</li>
              )}
            </ul>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function TeamBoard({ rows }: { rows: AdminOverview["teamBoard"] }) {
  const visible = rows.filter((r) => r.state !== "offline");
  return (
    <Card data-testid="team-board">
      <div className="flex items-center gap-2">
        <Radio className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
        <CardTitle>Live team board</CardTitle>
      </div>
      <CardDescription>Who is working on what, right now.</CardDescription>
      {visible.length === 0 ? (
        <p className="py-6 text-center text-sm text-slate-500">Nobody is checked in right now.</p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
          {visible.map((r) => (
            <li key={r.uid} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-200">
                  {r.name}{" "}
                  <Badge variant={r.fresh ? "success" : "neutral"}>
                    {r.state === "paused" ? "paused" : r.fresh ? "working" : "idle"}
                  </Badge>
                </p>
                <p className="truncate text-xs text-slate-500">
                  {r.taskTitle ? (
                    <>
                      {r.taskTitle}
                      {r.clientName ? ` · ${r.clientName}` : ""}
                      {r.statusKey ? ` · ${r.statusKey.replace("_", " ")}` : ""}
                    </>
                  ) : (
                    "No active task"
                  )}
                </p>
              </div>
              <span className="shrink-0 text-xs tabular-nums text-slate-400">
                {timeAgo(r.updatedAt)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export default function OverviewCommandCenter() {
  const queryClient = useQueryClient();
  const [rebuilt, setRebuilt] = useState(false);

  const overviewQ = useQuery({
    queryKey: ["stats", "overview"],
    queryFn: () => api<AdminOverview>("/stats/overview"),
    refetchInterval: 60_000
  });

  const rebuild = useMutation({
    mutationFn: () => api<{ ok: boolean }>("/stats/rebuild", { method: "POST" }),
    onSuccess: () => {
      setRebuilt(true);
      setTimeout(() => setRebuilt(false), 2500);
      void queryClient.invalidateQueries({ queryKey: ["stats", "overview"] });
    }
  });

  if (overviewQ.isLoading) {
    return (
      <Card>
        <CardTitle className="flex items-center gap-2">
          <Gauge className="h-5 w-5 text-brand-600" aria-hidden /> Overview
        </CardTitle>
        <p className="mt-3 animate-pulse text-sm text-slate-500">Loading live aggregates…</p>
      </Card>
    );
  }

  if (overviewQ.isError || !overviewQ.data) {
    return (
      <Alert variant="error" data-testid="overview-error">
        Could not load the overview.{" "}
        <button
          type="button"
          className="font-semibold underline"
          onClick={() => void overviewQ.refetch()}
        >
          Retry
        </button>
      </Alert>
    );
  }

  const data = overviewQ.data;
  const c = data.cards;
  const monthly = data.charts.monthly.slice(-6);

  return (
    <section className="mb-6" data-testid="overview-command-center">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-500">
          <Gauge className="h-4 w-4" aria-hidden /> Overview command center
        </h2>
        <div className="flex items-center gap-2">
          {rebuilt && (
            <span className="text-xs font-medium text-emerald-600" data-testid="rebuilt-ok">
              Stats rebuilt ✓
            </span>
          )}
          <Button
            size="sm"
            variant="secondary"
            onClick={() => rebuild.mutate()}
            disabled={rebuild.isPending}
            title="Recompute aggregates from source data"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${rebuild.isPending ? "animate-spin" : ""}`} />
            {rebuild.isPending ? "Rebuilding…" : "Rebuild stats"}
          </Button>
        </div>
      </div>

      {rebuild.isError && (
        <Alert variant="error" className="mb-3">
          Rebuild failed — try again.
        </Alert>
      )}

      {/* KPI tiles */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <KpiTile label="Clients" value={c.totalClients} hint={`${c.activeClients} active`} />
        <KpiTile
          label="In progress"
          value={c.tasksInProgress}
          hint={`of ${c.totalTasks} tasks`}
        />
        <KpiTile label="Overdue" value={c.overdueTasks} danger hint="past due date" />
        <KpiTile label="Awaiting approval" value={c.awaitingApproval} hint="waiting > 48h" />
        <KpiTile label="Done this week" value={c.completedThisWeek} hint="completed tasks" />
        <KpiTile label="Working now" value={c.employeesWorkingNow} hint="live presence" />
        <KpiTile
          label="Spend this month"
          value={fmtNum(c.spendThisMonth)}
          hint="ad spend"
        />
        <KpiTile label="Hours this month" value={fmtNum(c.hoursThisMonth)} hint="logged time" />
        <KpiTile
          label="Active clients"
          value={c.activeClients}
          hint={`${Math.max(0, c.totalClients - c.activeClients)} not active`}
        />
        <KpiTile label="Team size" value={data.teamBoard.length} hint="checked in ever" />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <AlertsPanel data={data} />
        <TeamBoard rows={data.teamBoard} />
      </div>

      {/* charts */}
      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card data-testid="chart-tasks-by-status">
          <div className="flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-brand-600" aria-hidden />
            <CardTitle className="text-sm">Tasks by status</CardTitle>
          </div>
          <div className="mt-3">
            <BarList
              testId="tasks-by-status"
              rows={data.charts.tasksByStatus}
              rowKey={(r) => r.key}
              emptyLabel="No tasks yet."
              valueOf={(r) => r.count}
              labelOf={(r) => r.label}
            />
          </div>
        </Card>

        <Card data-testid="chart-workload">
          <div className="flex items-center gap-2">
            <Users className="h-4 w-4 text-brand-600" aria-hidden />
            <CardTitle className="text-sm">Workload per employee</CardTitle>
          </div>
          <div className="mt-3">
            <BarList
              testId="workload"
              rows={data.charts.workload}
              rowKey={(r) => r.uid}
              emptyLabel="No assigned tasks."
              valueOf={(r) => r.activeTasks}
              labelOf={(r) => r.name}
            />
          </div>
        </Card>

        <Card data-testid="chart-client-progress">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden />
            <CardTitle className="text-sm">Client progress</CardTitle>
          </div>
          <div className="mt-3">
            <BarList
              testId="client-progress"
              rows={data.charts.clientProgress}
              rowKey={(r) => r.clientId}
              emptyLabel="No client tasks yet."
              valueOf={(r) => r.completed}
              labelOf={(r) => `${r.name} (${r.completed}/${r.total})`}
            />
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2" data-testid="chart-monthly">
          <div className="flex items-center gap-2">
            <CircleDollarSign className="h-4 w-4 text-pink-600" aria-hidden />
            <CardTitle className="text-sm">Monthly impressions & spend</CardTitle>
          </div>
          <CardDescription>Last {monthly.length} month(s) of imported metrics.</CardDescription>
          <div className="mt-3 h-56" data-testid="monthly-chart">
            {monthly.length === 0 ? (
              <p className="flex h-full items-center justify-center text-sm text-slate-500">
                No metrics imported yet.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={monthly} margin={{ top: 4, right: 8, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="month" tickFormatter={monthLabel} fontSize={11} />
                  <YAxis yAxisId="left" fontSize={11} />
                  <YAxis yAxisId="right" orientation="right" fontSize={11} />
                  <Tooltip
                    formatter={(value: number, name: string) =>
                      name === "spend" ? [`$${fmtNum(value)}`, "spend"] : [fmtNum(value), name]
                    }
                    labelFormatter={(label) => monthLabel(String(label))}
                  />
                  <Bar yAxisId="left" dataKey="impressions" fill="#6366f1" radius={[3, 3, 0, 0]} />
                  <Line
                    yAxisId="right"
                    type="monotone"
                    dataKey="spend"
                    stroke="#db2777"
                    strokeWidth={2}
                    dot={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>

        <Card data-testid="approval-turnaround">
          <div className="flex items-center gap-2">
            <Clock3 className="h-4 w-4 text-brand-600" aria-hidden />
            <CardTitle className="text-sm">Approval turnaround</CardTitle>
          </div>
          <p className="mt-3 text-3xl font-bold tabular-nums text-slate-900 dark:text-white">
            {data.charts.approvals.avgTurnaroundDays == null
              ? "—"
              : `${data.charts.approvals.avgTurnaroundDays}d`}
          </p>
          <p className="text-xs text-slate-500">average days to a client response</p>
          <ul className="mt-3 space-y-1.5">
            {Object.entries(data.charts.approvals.byResponse).map(([key, count]) => (
              <li key={key} className="flex items-center justify-between text-sm">
                <span className="capitalize text-slate-600 dark:text-slate-400">
                  {key.replace("_", " ")}
                </span>
                <span className="font-semibold tabular-nums">{count}</span>
              </li>
            ))}
            {Object.keys(data.charts.approvals.byResponse).length === 0 && (
              <li className="text-sm text-slate-500">No approvals logged yet.</li>
            )}
          </ul>
        </Card>
      </div>

      <p className="mt-3 text-right text-xs text-slate-400">
        Aggregates updated {timeAgo(data.statsUpdatedAt)} · refreshes every minute
      </p>
    </section>
  );
}
