import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Building2, Gauge, StickyNote, Trash2 } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { formatDateTime, formatDate } from "@/lib/utils";
import { ROUTES } from "@/lib/routes";
import type { PlatformAgency, PlatformAgencyLimits } from "@/lib/types";
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";
import { SuperAdminNav } from "@/components/shell/SuperAdminNav";
import { statusBadge } from "./AgenciesPage";

const PLAN_OPTIONS = ["free", "starter", "pro", "business"];

export default function AgencyDetailPage() {
  const { agencyId = "" } = useParams();
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ["platform-agency", agencyId],
    queryFn: () => api<PlatformAgency>(`/platform/agencies/${agencyId}`)
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["platform-agency", agencyId] });
    void queryClient.invalidateQueries({ queryKey: ["platform-agencies"] });
    void queryClient.invalidateQueries({ queryKey: ["platform-dashboard"] });
  };

  function flash(msg: string) {
    setSaved(msg);
    setTimeout(() => setSaved(null), 3000);
  }

  const statusAct = useMutation({
    mutationFn: ({ action, reason }: { action: "approve" | "suspend" | "reactivate"; reason?: string }) =>
      api<PlatformAgency>(`/platform/agencies/${agencyId}/${action}`, {
        method: "POST",
        body: action === "suspend" ? { reason: reason || "Suspended from platform panel" } : {}
      }),
    onSuccess: (_d, vars) => {
      setError(null);
      invalidate();
      flash(
        vars.action === "approve"
          ? "Agency approved."
          : vars.action === "suspend"
            ? "Agency suspended — members are blocked immediately."
            : "Agency reactivated."
      );
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Action failed.")
  });

  if (q.isLoading) {
    return (
      <DashboardShell workspaceLabel="Nuavantra Tech platform">
        <SuperAdminNav />
        <LoadingBlock label="Loading agency…" />
      </DashboardShell>
    );
  }
  if (q.isError || !q.data) {
    return (
      <DashboardShell workspaceLabel="Nuavantra Tech platform">
        <SuperAdminNav />
        <PageError message="Could not load this agency." onRetry={() => void q.refetch()} />
      </DashboardShell>
    );
  }

  const a = q.data;

  return (
    <DashboardShell workspaceLabel="Nuavantra Tech platform">
      <SuperAdminNav />
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link
            to={ROUTES.superAdminAgencies}
            className="mb-2 inline-flex items-center gap-1 text-xs text-slate-500 hover:text-brand-700 dark:text-slate-400"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> All agencies
          </Link>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-white">
            <Building2 className="h-6 w-6 text-brand-600 dark:text-brand-400" aria-hidden />
            {a.name}
          </h1>
          <p className="mt-1 font-mono text-xs text-slate-400">{a.id}</p>
        </div>
        <div className="flex items-center gap-2">{statusBadge(a.status)}</div>
      </div>

      {error && (
        <Alert variant="error" className="mb-4">
          {error}
        </Alert>
      )}
      {saved && (
        <Alert variant="success" className="mb-4">
          {saved}
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardTitle>Overview</CardTitle>
          <CardDescription>Metadata and counts only.</CardDescription>
          <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3">
            {[
              ["Owner", a.ownerEmail || a.ownerId],
              ["Employees", String(a.employeeCount)],
              ["Clients", String(a.clientCount)],
              ["Plan", a.plan],
              ["Created", formatDate(a.createdAt)],
              ["Last active", formatDateTime(a.lastActivityAt)]
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-xs uppercase tracking-wide text-slate-500">{label}</dt>
                <dd className="mt-0.5 break-words text-sm font-medium text-slate-800 dark:text-slate-200">
                  {value || "—"}
                </dd>
              </div>
            ))}
          </dl>
          {a.suspensionReason && (
            <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700 dark:bg-red-950/40 dark:text-red-300">
              Suspension reason: {a.suspensionReason}
            </p>
          )}
        </Card>

        <StatusActions
          status={a.status}
          pending={statusAct.isPending}
          onAction={(action, reason) => statusAct.mutate({ action, reason })}
        />

        <LimitsCard agency={a} onSaved={flash} onError={setError} onDone={invalidate} />
        <NotesCard agency={a} onSaved={flash} onError={setError} onDone={invalidate} />

        <div className="lg:col-span-2">
          <DangerCard agency={a} onSaved={flash} onError={setError} onDone={invalidate} />
        </div>
      </div>
    </DashboardShell>
  );
}

function StatusActions({
  status,
  pending,
  onAction
}: {
  status: PlatformAgency["status"];
  pending: boolean;
  onAction: (action: "approve" | "suspend" | "reactivate", reason?: string) => void;
}) {
  const [reason, setReason] = useState("");
  return (
    <Card>
      <CardTitle>Status actions</CardTitle>
      <CardDescription>
        Approve pending agencies, suspend (blocks every member instantly) or reactivate.
      </CardDescription>
      <div className="mt-4 space-y-3">
        {status === "active" && (
          <>
            <div>
              <Label htmlFor="suspend-reason">Suspension reason</Label>
              <Input
                id="suspend-reason"
                data-testid="suspend-reason"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="e.g. payment issue"
                maxLength={500}
                className="mt-1"
              />
            </div>
            <Button
              variant="danger"
              disabled={pending}
              onClick={() => onAction("suspend", reason)}
            >
              Suspend agency
            </Button>
          </>
        )}
        {status === "pending" && (
          <Button disabled={pending} onClick={() => onAction("approve")}>
            Approve agency
          </Button>
        )}
        {status === "suspended" && (
          <Button variant="secondary" disabled={pending} onClick={() => onAction("reactivate")}>
            Reactivate agency
          </Button>
        )}
        {status === "deleted" && (
          <p className="text-sm text-slate-500">
            This agency was soft-deleted. Deletion is final — members stay blocked.
          </p>
        )}
      </div>
    </Card>
  );
}

function LimitsCard({
  agency,
  onSaved,
  onError,
  onDone
}: {
  agency: PlatformAgency;
  onSaved: (msg: string) => void;
  onError: (msg: string) => void;
  onDone: () => void;
}) {
  const plans = PLAN_OPTIONS.includes(agency.plan)
    ? PLAN_OPTIONS
    : [agency.plan, ...PLAN_OPTIONS];
  const [plan, setPlan] = useState(agency.plan);
  const [maxEmployees, setMaxEmployees] = useState(String(agency.maxEmployees ?? ""));
  const [maxClients, setMaxClients] = useState(String(agency.maxClients ?? ""));

  useEffect(() => {
    setPlan(agency.plan);
    setMaxEmployees(String(agency.maxEmployees ?? ""));
    setMaxClients(String(agency.maxClients ?? ""));
  }, [agency]);

  const save = useMutation({
    mutationFn: () => {
      const body: PlatformAgencyLimits = { plan };
      if (maxEmployees.trim()) body.maxEmployees = Number(maxEmployees);
      if (maxClients.trim()) body.maxClients = Number(maxClients);
      return api<PlatformAgency>(`/platform/agencies/${agency.id}/limits`, {
        method: "PATCH",
        body
      });
    },
    onSuccess: () => {
      onError("");
      onSaved("Limits saved.");
      onDone();
    },
    onError: (e) => onError(e instanceof Error ? e.message : "Could not save limits.")
  });

  return (
    <Card>
      <div className="flex items-center gap-2">
        <Gauge className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
        <CardTitle>Plan & limits</CardTitle>
      </div>
      <CardDescription>Applies to invitations and client creation immediately.</CardDescription>
      <form
        className="mt-4 space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <Label htmlFor="plan">Plan</Label>
            <select
              id="plan"
              data-testid="plan-select"
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
              value={plan}
              onChange={(e) => setPlan(e.target.value)}
            >
              {plans.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
          <div>
            <Label htmlFor="max-employees">Max employees</Label>
            <Input
              id="max-employees"
              data-testid="max-employees"
              type="number"
              min={1}
              max={1000}
              value={maxEmployees}
              onChange={(e) => setMaxEmployees(e.target.value)}
              className="mt-1"
            />
          </div>
          <div>
            <Label htmlFor="max-clients">Max clients</Label>
            <Input
              id="max-clients"
              data-testid="max-clients"
              type="number"
              min={1}
              max={10000}
              value={maxClients}
              onChange={(e) => setMaxClients(e.target.value)}
              className="mt-1"
            />
          </div>
        </div>
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save limits"}
        </Button>
      </form>
    </Card>
  );
}

function NotesCard({
  agency,
  onSaved,
  onError,
  onDone
}: {
  agency: PlatformAgency;
  onSaved: (msg: string) => void;
  onError: (msg: string) => void;
  onDone: () => void;
}) {
  const [notes, setNotes] = useState(agency.internalNotes ?? "");
  useEffect(() => {
    setNotes(agency.internalNotes ?? "");
  }, [agency]);

  const save = useMutation({
    mutationFn: () =>
      api<PlatformAgency>(`/platform/agencies/${agency.id}/notes`, {
        method: "PATCH",
        body: { internalNotes: notes }
      }),
    onSuccess: () => {
      onError("");
      onSaved("Internal notes saved.");
      onDone();
    },
    onError: (e) => onError(e instanceof Error ? e.message : "Could not save notes.")
  });

  return (
    <Card>
      <div className="flex items-center gap-2">
        <StickyNote className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
        <CardTitle>Internal notes</CardTitle>
      </div>
      <CardDescription>Visible to Nuavantra Tech operators only — never to the agency.</CardDescription>
      <form
        className="mt-4 space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <textarea
          id="internal-notes"
          data-testid="internal-notes"
          className="min-h-[100px] w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          maxLength={2000}
          placeholder="Context for other operators…"
        />
        <p className="text-xs text-slate-400">{notes.length}/2000</p>
        <Button type="submit" variant="secondary" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save notes"}
        </Button>
      </form>
    </Card>
  );
}

function DangerCard({
  agency,
  onSaved,
  onError,
  onDone
}: {
  agency: PlatformAgency;
  onSaved: (msg: string) => void;
  onError: (msg: string) => void;
  onDone: () => void;
}) {
  const [reason, setReason] = useState("");
  const remove = useMutation({
    mutationFn: () =>
      api<PlatformAgency>(`/platform/agencies/${agency.id}/delete`, {
        method: "POST",
        body: { reason: reason || "Soft-deleted from platform panel" }
      }),
    onSuccess: () => {
      onError("");
      onSaved("Agency soft-deleted. Members are blocked immediately.");
      onDone();
    },
    onError: (e) => onError(e instanceof Error ? e.message : "Could not delete agency.")
  });

  if (agency.status === "deleted") return null;

  return (
    <Card className="border-red-200 dark:border-red-900">
      <div className="flex items-center gap-2">
        <Trash2 className="h-5 w-5 text-red-600 dark:text-red-400" aria-hidden />
        <CardTitle>Soft delete</CardTitle>
      </div>
      <CardDescription>
        Hides the agency and blocks every member on their next request. Deletion is final —
        the record is kept for audit only.
      </CardDescription>
      <form
        className="mt-4 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (
            window.confirm(
              `Soft delete "${agency.name}"? All members lose access immediately.`
            )
          ) {
            remove.mutate();
          }
        }}
      >
        <div className="min-w-[240px] flex-1">
          <Label htmlFor="delete-reason">Reason</Label>
          <Input
            id="delete-reason"
            data-testid="delete-reason"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="e.g. policy violation"
            maxLength={500}
            className="mt-1"
          />
        </div>
        <Button type="submit" variant="danger" disabled={remove.isPending}>
          {remove.isPending ? "Deleting…" : "Soft delete agency"}
        </Button>
      </form>
    </Card>
  );
}
