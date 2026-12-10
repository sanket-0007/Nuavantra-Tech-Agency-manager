import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, UserCog, Users } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { AdminNav } from "@/components/shell/AdminNav";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { Paged } from "@/lib/types";
import { effectiveStatus, usePresenceBoard } from "@/hooks/useRealtime";
import { useAuth } from "@/hooks/useAuth";

interface EmployeeRow {
  uid: string;
  email: string;
  displayName: string | null;
  role: string;
  jobTitle: string | null;
  status: string;
  permissions: Record<string, boolean>;
  effectivePermissions: string[];
  activeTasks: number;
  lastLoginAt?: string | null;
}

/** Every permission an owner may grant/toggle for an employee (never platform:manage). */
const TOGGLEABLE = [
  "agency:read",
  "agency:update",
  "employees:read",
  "employees:invite",
  "employees:update",
  "clients:read",
  "clients:write",
  "services:read",
  "services:write",
  "tasks:read",
  "tasks:write",
  "approvals:write",
  "metrics:read",
  "metrics:write",
  "dailyReports:read",
  "dailyReports:write",
  "timeEntries:write",
  "finance:read",
  "finance:write",
  "reports:read",
  "settings:write",
  "notifications:read",
  "presence:read"
] as const;

const GRANTABLE_GROUPS: { label: string; perms: readonly string[] }[] = [
  { label: "Clients & services", perms: ["clients:read", "clients:write", "services:read", "services:write"] },
  { label: "Tasks & approvals", perms: ["tasks:read", "tasks:write", "approvals:write"] },
  { label: "Metrics & reports", perms: ["metrics:read", "metrics:write", "adSpend:read", "dailyReports:read", "dailyReports:write", "reports:read", "finance:read"] },
  { label: "Agency", perms: ["agency:read", "agency:update", "employees:read", "employees:invite", "employees:update", "settings:write", "timeEntries:write", "notifications:read", "presence:read"] }
];

function PermissionEditor({ employee, onSaved }: { employee: EmployeeRow; onSaved: () => void }) {
  const [overrides, setOverrides] = useState<Record<string, boolean>>({ ...employee.permissions });
  const [error, setError] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: () =>
      api(`/employees/${employee.uid}`, { method: "PATCH", body: { permissions: overrides } }),
    onSuccess: () => {
      setError(null);
      onSaved();
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not save permissions.")
  });

  const effective = (perm: string): boolean => {
    if (perm in overrides) return overrides[perm];
    return employee.effectivePermissions.includes(perm);
  };

  return (
    <div className="mt-4 rounded-lg bg-slate-50 p-4 dark:bg-slate-900/60">
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-semibold text-slate-700 dark:text-slate-200">
          <ShieldCheck className="h-4 w-4 text-brand-600" aria-hidden />
          Permission toggles — effective now: {employee.effectivePermissions.length} of{" "}
          {TOGGLEABLE.length}
        </p>
        <Button
          size="sm"
          onClick={() => save.mutate()}
          disabled={save.isPending}
        >
          {save.isPending ? "Saving…" : "Save"}
        </Button>
      </div>
      {error && (
        <Alert variant="error" className="mb-3">
          {error}
        </Alert>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {GRANTABLE_GROUPS.map((g) => (
          <div key={g.label}>
            <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
              {g.label}
            </p>
            <ul className="space-y-1.5">
              {g.perms.map((perm) => (
                <li key={perm} className="flex items-center justify-between gap-2">
                  <label
                    htmlFor={`${employee.uid}-${perm}`}
                    className="cursor-pointer text-sm text-slate-600 dark:text-slate-300"
                  >
                    {perm}
                  </label>
                  <input
                    id={`${employee.uid}-${perm}`}
                    type="checkbox"
                    checked={effective(perm)}
                    onChange={(e) =>
                      setOverrides((prev) => ({ ...prev, [perm]: e.target.checked }))
                    }
                    className="h-5 w-5 shrink-0 rounded border-slate-300"
                  />
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <p className="mt-3 text-xs text-slate-400">
        platform:manage can never be granted here. Changes apply to the employee's next request.
      </p>
    </div>
  );
}

function EmployeeCard({ emp, onChanged }: { emp: EmployeeRow; onChanged: () => void }) {
  const [editing, setEditing] = useState(false);
  const queryClient = useQueryClient();

  const patch = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api(`/employees/${emp.uid}`, { method: "PATCH", body }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["employees"] });
      onChanged();
    }
  });

  const workloadPct = Math.min(100, emp.activeTasks * 20);

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate font-semibold text-slate-900 dark:text-white">
            {emp.displayName || emp.email}
          </p>
          <p className="mt-0.5 truncate text-xs text-slate-500">
            {emp.jobTitle || "Team member"} · {emp.email}
            {emp.lastLoginAt ? ` · last seen ${formatDate(emp.lastLoginAt)}` : ""}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Badge variant={emp.role === "agencyAdmin" ? "default" : "neutral"}>
            {emp.role === "agencyAdmin" ? "Owner" : "Employee"}
          </Badge>
          <Badge variant={emp.status === "active" ? "success" : "danger"}>{emp.status}</Badge>
        </div>
      </div>

      {/* workload */}
      <div className="mt-3">
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>Workload</span>
          <span className="font-medium">{emp.activeTasks} open task(s)</span>
        </div>
        <div
          className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"
          role="meter"
          aria-valuenow={emp.activeTasks}
          aria-valuemin={0}
          aria-label={`Workload: ${emp.activeTasks} open tasks`}
        >
          <div
            className={`h-full rounded-full ${
              emp.activeTasks >= 8 ? "bg-red-500" : emp.activeTasks >= 4 ? "bg-amber-500" : "bg-emerald-500"
            }`}
            style={{ width: `${Math.max(workloadPct, emp.activeTasks > 0 ? 8 : 0)}%` }}
          />
        </div>
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={() => setEditing((v) => !v)}>
          <UserCog className="h-3.5 w-3.5" aria-hidden />{" "}
          {editing ? "Hide permissions" : "Permissions"}
        </Button>
        <select
          aria-label={`Role for ${emp.displayName || emp.email}`}
          className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          value={emp.role}
          onChange={(e) => patch.mutate({ role: e.target.value })}
          disabled={patch.isPending}
        >
          <option value="employee">Employee</option>
          <option value="agencyAdmin">Owner</option>
        </select>
        <Button
          size="sm"
          variant={emp.status === "active" ? "ghost" : "secondary"}
          className={emp.status === "active" ? "text-red-600" : "text-emerald-700"}
          onClick={() =>
            patch.mutate({ status: emp.status === "active" ? "disabled" : "active" })
          }
          disabled={patch.isPending}
        >
          {emp.status === "active" ? "Disable" : "Enable"}
        </Button>
      </div>

      {editing && <PermissionEditor employee={emp} onSaved={onChanged} />}
    </Card>
  );
}

function PresenceBoard() {
  const { me } = useAuth();
  const { rows, error, source } = usePresenceBoard(me?.agency?.id, true);

  return (
    <Card className="mb-6">
      <div className="flex items-center justify-between gap-2">
        <CardTitle className="flex items-center gap-2">
          <span className="relative flex h-2.5 w-2.5" aria-hidden>
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
            <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500" />
          </span>
          Live team board
        </CardTitle>
        <span className="text-xs text-slate-400">
          {source === "realtime" ? "realtime" : source === "poll" ? "refreshing every 15s" : "off"}
        </span>
      </div>
      <CardDescription>
        Presence as your team sets it — stale heartbeats (over 2.5 min) show as offline.
      </CardDescription>
      {error && <Alert variant="error" className="mt-3">{error}</Alert>}
      <ul className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {rows.length === 0 && !error && (
          <li className="text-sm text-slate-500">
            Nobody has started a session yet — ask your team to hit "Working".
          </li>
        )}
        {rows.map((r) => {
          const eff = effectiveStatus(r);
          return (
            <li key={r.uid} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2.5 dark:border-slate-800">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-100">
                  {r.displayName || r.uid}
                </p>
                <p className="truncate text-xs text-slate-500">
                  {eff === "working" ? (r.taskId ? "working on a task" : "on the clock") : eff === "paused" ? "on a break" : "offline"}
                </p>
              </div>
              <span
                aria-label={eff}
                className={`h-3 w-3 shrink-0 rounded-full ${
                  eff === "working" ? "bg-emerald-500" : eff === "paused" ? "bg-amber-500" : "bg-slate-400"
                }`}
              />
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

export default function EmployeesPage() {
  const queryClient = useQueryClient();

  const roster = useQuery({
    queryKey: ["employees", "full"],
    queryFn: () => api<Paged<EmployeeRow>>("/employees?limit=100")
  });

  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["employees"] });

  return (
    <DashboardShell workspaceLabel="Employees">
      <AdminNav />
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Employees</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Roles, per-person permission toggles and live workload — everything here is enforced by
          the API on every request.
        </p>
      </div>

      <PresenceBoard />

      {roster.isLoading ? (
        <LoadingBlock label="Loading roster…" />
      ) : roster.isError ? (
        <PageError message="Could not load employees." onRetry={() => void roster.refetch()} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {(roster.data?.items || []).map((emp) => (
            <EmployeeCard key={emp.uid} emp={emp} onChanged={refresh} />
          ))}
        </div>
      )}

      <Card className="mt-6">
        <CardTitle className="flex items-center gap-2">
          <Users className="h-5 w-5 text-brand-600" aria-hidden /> How permissions work
        </CardTitle>
        <CardDescription>
          Owners hold every agency permission automatically. Employees start from the default set
          and the toggles above add or remove specific ones — <code>platform:manage</code>{" "}
          (platform console) can never be granted to an agency user.
        </CardDescription>
      </Card>
    </DashboardShell>
  );
}
