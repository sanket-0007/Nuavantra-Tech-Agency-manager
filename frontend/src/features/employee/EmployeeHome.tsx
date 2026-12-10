import { useEffect, useState } from "react";
import { EmployeePage } from "@/features/employee/EmployeeTabBar";
import { useSetPresence } from "@/hooks/useRealtime";
import { useQuery } from "@tanstack/react-query";
import { Bell, CalendarCheck, ClipboardList, PlayCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { ROUTES } from "@/lib/routes";
import { Link } from "react-router-dom";
import type { KanbanBoardData } from "@/lib/types";

type TeamPaged = {
  items: Array<{
    uid: string;
    displayName: string | null;
    email: string;
    jobTitle: string | null;
    role: string;
  }>;
  nextCursor: string | null;
};
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";
import { PlatformNotices } from "@/components/shell/PlatformNotices";

export default function EmployeeHome() {
  const { me } = useAuth();

  // Real data: the employee's own assigned clients list arrives with the clients
  // module. For Phase 1 we show honest "Coming soon" states — never fake data.
  const teamQ = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<TeamPaged>("/employees?limit=25")
  });

  // real task data for the home cards (same board the tasks page renders)
  const boardQ = useQuery({
    queryKey: ["kanban", "home"],
    queryFn: () => api<KanbanBoardData>("/tasks/board")
  });
  const today = new Date().toISOString().slice(0, 10);
  const allTasks = boardQ.data ? Object.values(boardQ.data.columns).flat() : [];
  const mineOpen = allTasks.filter(
    (t) => t.assigneeUid === me?.user.uid && !t.completedAt
  );
  const dueToday = mineOpen.filter((t) => t.dueDate === today);

  return (
    <EmployeePage>
    <DashboardShell workspaceLabel={me?.agency?.name || "My workspace"}>

      <PlatformNotices />
      <PresenceControls />
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          My Day{me?.user.displayName ? `, ${(me.user.displayName || "").split(" ")[0]}` : ""}
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          {me?.user.jobTitle ? `${me.user.jobTitle} · ` : ""}
          Signed in as {me?.user.email}
        </p>
      </div>

      {/* Start working — presence status lives in the controls above */}
      <Card className="mb-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="rounded-full bg-brand-50 p-3 text-brand-600 dark:bg-brand-950 dark:text-brand-400">
              <PlayCircle className="h-6 w-6" aria-hidden />
            </span>
            <div>
              <CardTitle>Ready to work?</CardTitle>
              <CardDescription>
                Use &ldquo;Start working&rdquo; above to set your status — your owner sees it live
                on the team board. Pick up tasks from the Kanban board.
              </CardDescription>
            </div>
          </div>
          <Link
            to={ROUTES.employeeTasks}
            className="text-sm font-semibold text-brand-700 hover:underline dark:text-brand-300"
          >
            Open board →
          </Link>
        </div>
      </Card>

      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        <Card>
          <div className="flex items-center gap-2">
            <CalendarCheck className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
            <CardTitle>Due today</CardTitle>
          </div>
          {boardQ.isLoading ? (
            <div className="mt-4 flex h-24 items-center justify-center text-sm text-slate-500">
              Loading your tasks…
            </div>
          ) : boardQ.isError ? (
            <div className="mt-4 flex h-24 items-center justify-center text-sm text-slate-500">
              Could not load tasks.
            </div>
          ) : dueToday.length === 0 ? (
            <div className="mt-4 flex h-24 items-center justify-center rounded-lg border border-dashed border-slate-300 text-sm text-slate-500 dark:border-slate-700">
              Nothing due today 🎉
            </div>
          ) : (
            <ul className="mt-3 space-y-1.5">
              {dueToday.slice(0, 4).map((t) => (
                <li key={t.id} className="truncate rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-100">
                  {t.title}
                </li>
              ))}
              {dueToday.length > 4 && (
                <li className="px-1 text-xs text-slate-500">
                  +{dueToday.length - 4} more
                </li>
              )}
            </ul>
          )}
        </Card>

        <Card>
          <div className="flex items-center gap-2">
            <ClipboardList className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
            <CardTitle>My tasks</CardTitle>
          </div>
          <div className="mt-4 flex h-24 flex-col items-center justify-center gap-1 rounded-lg border border-slate-200 dark:border-slate-800">
            <span className="text-3xl font-bold text-slate-900 dark:text-slate-100">
              {boardQ.data ? mineOpen.length : "—"}
            </span>
            <span className="text-xs text-slate-500">open tasks assigned to you</span>
          </div>
          <Link
            to={ROUTES.employeeTasks}
            className="mt-3 inline-block text-sm font-semibold text-brand-700 hover:underline dark:text-brand-300"
          >
            Open Kanban board →
          </Link>
        </Card>

        <Link
          to={ROUTES.employeeClients}
          className="card flex h-full flex-col justify-between p-6 hover:border-brand-300 dark:hover:border-brand-700"
        >
          <div>
            <h3 className="font-semibold text-slate-800 dark:text-slate-200">Assigned clients</h3>
            <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
              Basic info, brand kit and Live Links for the clients you handle.
            </p>
          </div>
          <span className="mt-4 text-sm font-semibold text-brand-700 dark:text-brand-300">
            Open →
          </span>
        </Link>

        <Link
          to={ROUTES.employeeReports}
          className="card flex h-full flex-col justify-between p-6 hover:border-brand-300 dark:hover:border-brand-700"
        >
          <div>
            <h3 className="font-semibold text-slate-800 dark:text-slate-200">
              Daily report &amp; time
            </h3>
            <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
              Your report for today, earlier days and time entries — your own records only.
            </p>
          </div>
          <span className="mt-4 text-sm font-semibold text-brand-700 dark:text-brand-300">
            Open →
          </span>
        </Link>

        <Card>
          <div className="flex items-center gap-2">
            <Bell className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
            <CardTitle>Notifications</CardTitle>
          </div>
          <CardDescription>
            New tasks, mentions, approvals and deadlines arrive live in the bell 🔔 in the top
            bar — click it any time to catch up.
          </CardDescription>
        </Card>
      </div>

      {/* Teammates — real data from the API */}
      <Card className="mt-6">
        <CardTitle>My team</CardTitle>
        <CardDescription>Everyone in your workspace.</CardDescription>
        <div className="mt-3">
          {teamQ.isLoading ? (
            <LoadingBlock label="Loading team…" />
          ) : teamQ.isError ? (
            <PageError message="Could not load your team." onRetry={() => void teamQ.refetch()} />
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {(teamQ.data?.items ?? []).map((u) => (
                <li key={u.uid} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-200">
                      {u.displayName || u.email}
                    </p>
                    <p className="truncate text-xs text-slate-500">{u.jobTitle || u.email}</p>
                  </div>
                  <Badge variant={u.role === "agencyAdmin" ? "default" : "neutral"}>
                    {u.role === "agencyAdmin" ? "Owner" : "Teammate"}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>
    </DashboardShell>
    </EmployeePage>
  );
}


function PresenceControls() {
  const { set } = useSetPresence();
  const [status, setStatus] = useState<"working" | "paused" | "offline">("working");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  // Heartbeat: re-assert presence every 60s while active so the board never
  // misreads an idle-but-working teammate as stale (stale window is 150s).
  useEffect(() => {
    if (status === "offline") return;
    const timer = setInterval(() => {
      void set(status).catch(() => {
        /* transient failure — next heartbeat or action retries */
      });
    }, 60_000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status]);

  const change = async (next: "working" | "paused" | "offline") => {
    setBusy(true);
    setMsg(null);
    try {
      await set(next);
      setStatus(next);
      setMsg(next === "working" ? "You're on the clock ⏱" : next === "paused" ? "Paused — back soon" : "Marked offline");
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Could not update presence.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="mb-6">
      <CardTitle>My presence</CardTitle>
      <CardDescription>
        The owner sees this live on the team board. Stale updates show as offline automatically.
      </CardDescription>
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <button
          onClick={() => void change("working")}
          disabled={busy}
          aria-pressed={status === "working"}
          className={`min-h-[56px] rounded-xl border-2 px-4 py-3 text-sm font-semibold transition-colors ${
            status === "working"
              ? "border-emerald-500 bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40"
              : "border-slate-200 text-slate-600 hover:border-emerald-300 dark:border-slate-700 dark:text-slate-300"
          }`}
        >
          ▶ Working
        </button>
        <button
          onClick={() => void change("paused")}
          disabled={busy}
          aria-pressed={status === "paused"}
          className={`min-h-[56px] rounded-xl border-2 px-4 py-3 text-sm font-semibold transition-colors ${
            status === "paused"
              ? "border-amber-500 bg-amber-50 text-amber-700 dark:bg-amber-950/40"
              : "border-slate-200 text-slate-600 hover:border-amber-300 dark:border-slate-700 dark:text-slate-300"
          }`}
        >
          ⏸ Paused
        </button>
        <button
          onClick={() => void change("offline")}
          disabled={busy}
          aria-pressed={status === "offline"}
          className={`min-h-[56px] rounded-xl border-2 px-4 py-3 text-sm font-semibold transition-colors ${
            status === "offline"
              ? "border-slate-500 bg-slate-100 text-slate-700 dark:bg-slate-800"
              : "border-slate-200 text-slate-600 hover:border-slate-400 dark:border-slate-700 dark:text-slate-300"
          }`}
        >
          ⏹ Offline
        </button>
      </div>
      {msg && <p className="mt-3 text-sm text-slate-500">{msg}</p>}
    </Card>
  );
}
