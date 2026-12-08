import { EmployeePage } from "@/features/employee/EmployeeTabBar";
import { useQuery } from "@tanstack/react-query";
import { CalendarCheck, ClipboardList, PlayCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";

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
  ComingSoonCard,
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";

export default function EmployeeHome() {
  const { me } = useAuth();

  // Real data: the employee's own assigned clients list arrives with the clients
  // module. For Phase 1 we show honest "Coming soon" states — never fake data.
  const teamQ = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<TeamPaged>("/employees?limit=25")
  });

  return (
    <EmployeePage>
    <DashboardShell workspaceLabel={me?.agency?.name || "My workspace"}>
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          My Day{me?.user.displayName ? `, ${(me.user.displayName || "").split(" ")[0]}` : ""}
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          {me?.user.jobTitle ? `${me.user.jobTitle} · ` : ""}
          Signed in as {me?.user.email}
        </p>
      </div>

      {/* Start working — honest placeholder until tasks land */}
      <Card className="mb-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="rounded-full bg-brand-50 p-3 text-brand-600 dark:bg-brand-950 dark:text-brand-400">
              <PlayCircle className="h-6 w-6" aria-hidden />
            </span>
            <div>
              <CardTitle>Currently working on</CardTitle>
              <CardDescription>
                The &ldquo;Start working&rdquo; button activates with your first task (next phase).
              </CardDescription>
            </div>
          </div>
          <Badge variant="neutral">No active task</Badge>
        </div>
      </Card>

      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        <Card>
          <div className="flex items-center gap-2">
            <CalendarCheck className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
            <CardTitle>Due today</CardTitle>
          </div>
          <div className="mt-4 flex h-24 items-center justify-center rounded-lg border border-dashed border-slate-300 text-sm text-slate-500 dark:border-slate-700">
            Tasks appear here once your owner adds them — coming in the next phase.
          </div>
        </Card>

        <Card>
          <div className="flex items-center gap-2">
            <ClipboardList className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
            <CardTitle>My tasks</CardTitle>
          </div>
          <div className="mt-4 flex h-24 items-center justify-center rounded-lg border border-dashed border-slate-300 text-sm text-slate-500 dark:border-slate-700">
            Kanban and list views arrive with the tasks module.
          </div>
        </Card>

        <ComingSoonCard
          title="Assigned clients"
          detail="Basic info, brand kit and Live Links for the clients you handle."
        />
        <ComingSoonCard
          title="Daily report"
          detail="Done today / pending / blockers / hours — your own records only."
        />
        <ComingSoonCard
          title="Time entries"
          detail="Log time against tasks, visible to your owner."
        />
        <ComingSoonCard
          title="Notifications"
          detail="New tasks, mentions, approvals and deadlines."
        />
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
