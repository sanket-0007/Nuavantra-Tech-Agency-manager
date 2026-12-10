import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle, Copy, MailPlus, Users } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { InviteCreated, InviteSummary, MeResponse, Paged } from "@/lib/types";
import { useAuth } from "@/hooks/useAuth";
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";
import { AdminNav } from "@/components/shell/AdminNav";
import { PlatformNotices } from "@/components/shell/PlatformNotices";
import OverviewCommandCenter from "@/features/admin/OverviewCommandCenter";
import { Link } from "react-router-dom";
import { ROUTES } from "@/lib/routes";

const JOB_ROLES = [
  "Graphic Designer",
  "Video Editor",
  "Meta Ads Specialist",
  "Google Ads Specialist",
  "SEO Executive",
  "Web Developer",
  "Content Writer",
  "Account Manager",
  "Other"
];

function InvitePanel() {
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [jobTitle, setJobTitle] = useState(JOB_ROLES[0]);
  const [created, setCreated] = useState<InviteCreated | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const invites = useQuery({
    queryKey: ["invites"],
    queryFn: () => api<Paged<InviteSummary>>("/invites?status=pending&limit=25")
  });

  const createInvite = useMutation({
    mutationFn: () =>
      api<InviteCreated>("/invites", {
        method: "POST",
        body: {
          email: email.trim(),
          displayName: name.trim() || undefined,
          jobTitle: jobTitle === "Other" ? undefined : jobTitle
        }
      }),
    onSuccess: (data) => {
      setCreated(data);
      setEmail("");
      setName("");
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["invites"] });
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not create invite.")
  });

  const revoke = useMutation({
    mutationFn: (id: string) => api(`/invites/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setCreated(null);
      void queryClient.invalidateQueries({ queryKey: ["invites"] });
    }
  });

  const joinUrl = created ? `${window.location.origin}${created.joinPath}` : "";

  return (
    <Card>
      <div className="flex items-center gap-2">
        <MailPlus className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
        <CardTitle>Invite your team</CardTitle>
      </div>
      <CardDescription>
        Create a single-use invite link (valid 7 days) and share it with your employee.
      </CardDescription>

      {error && (
        <Alert variant="error" className="mt-4">
          {error}
        </Alert>
      )}

      <form
        className="mt-4 grid gap-3 sm:grid-cols-[1fr_1fr_auto_auto]"
        onSubmit={(e) => {
          e.preventDefault();
          if (email.trim()) createInvite.mutate();
        }}
      >
        <div>
          <Label htmlFor="invite-email" className="sr-only">
            Employee email
          </Label>
          <Input
            id="invite-email"
            type="email"
            required
            placeholder="employee@agency.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="invite-name" className="sr-only">
            Employee name
          </Label>
          <Input
            id="invite-name"
            placeholder="Employee name (optional)"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="invite-role" className="sr-only">
            Job role
          </Label>
          <select
            id="invite-role"
            value={jobTitle}
            onChange={(e) => setJobTitle(e.target.value)}
            className="h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            {JOB_ROLES.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </div>
        <Button type="submit" disabled={createInvite.isPending}>
          {createInvite.isPending ? "Creating…" : "Create invite"}
        </Button>
      </form>

      {created && (
        <div className="mt-4 rounded-lg border border-brand-200 bg-brand-50 p-3 dark:border-brand-900 dark:bg-brand-950/50">
          <p className="text-xs font-semibold text-brand-700 dark:text-brand-300">
            Invite ready — share this link (shown once):
          </p>
          <div className="mt-2 flex items-center gap-2">
            <code className="flex-1 truncate rounded bg-white px-2 py-1.5 text-xs dark:bg-slate-950">
              {joinUrl}
            </code>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                void navigator.clipboard?.writeText(joinUrl);
                setCopied(true);
                setTimeout(() => setCopied(false), 2000);
              }}
            >
              <Copy className="h-3.5 w-3.5" /> {copied ? "Copied" : "Copy"}
            </Button>
          </div>
          <p className="mt-2 text-xs text-brand-700/80 dark:text-brand-300/80">
            Expires {formatDate(created.expiresAt)} · sent to {created.email}
          </p>
        </div>
      )}

      <div className="mt-5">
        <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
          Pending invites
        </h4>
        {invites.isLoading ? (
          <LoadingBlock label="Loading invites…" />
        ) : invites.isError ? (
          <PageError message="Could not load invites." onRetry={() => void invites.refetch()} />
        ) : (invites.data?.items.length ?? 0) === 0 ? (
          <p className="text-sm text-slate-500">No pending invites yet.</p>
        ) : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {invites.data!.items.map((inv) => (
              <li key={inv.id} className="flex items-center justify-between gap-3 py-2.5">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-200">
                    {inv.email}
                  </p>
                  <p className="text-xs text-slate-500">
                    {inv.jobTitle || "Team member"} · expires {formatDate(inv.expiresAt)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="warning">{inv.status}</Badge>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => revoke.mutate(inv.id)}
                    disabled={revoke.isPending}
                  >
                    Revoke
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}

export default function AdminHome() {
  const { me, loadMe } = useAuth();

  const agencyQ = useQuery({
    queryKey: ["agency"],
    queryFn: () => api<MeResponse["agency"]>("/agencies/me")
  });
  const servicesQ = useQuery({
    queryKey: ["services"],
    queryFn: () => api<Paged<{ id: string }>>("/services?limit=50")
  });
  const clientsQ = useQuery({
    queryKey: ["clients"],
    queryFn: () => api<Paged<{ id: string }>>("/clients?limit=50")
  });
  const employeesQ = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<Paged<{ uid: string; email: string; displayName: string | null; jobTitle: string | null; role: string; status: string }>>(
      "/employees?limit=25"
    )
  });

  const steps: { done: boolean; title: string; detail: string; soon?: boolean; to?: string }[] = [
    {
      done: !!me?.agency,
      title: "Workspace created",
      detail: "Your agency workspace is live."
    },
    {
      done: (employeesQ.data?.items.length ?? 0) > 1,
      title: "Invite your first employee",
      detail: "Use the invite panel to add a team member."
    },
    {
      done: (servicesQ.data?.items.length ?? 0) > 0,
      title: "Add your service catalog",
      detail: "Define what your agency sells.",
      to: ROUTES.adminServices
    },
    {
      done: (clientsQ.data?.items.length ?? 0) > 0,
      title: "Add your first client",
      detail: "Client accounts with status and brand kits.",
      to: ROUTES.adminClients
    }
  ];

  return (
    <DashboardShell workspaceLabel={agencyQ.data?.name || me?.agency?.name || "Agency dashboard"}>
      <AdminNav />
      <PlatformNotices />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
            Welcome{(me?.user.displayName ? `, ${me.user.displayName.split(" ")[0]}` : "")} 👋
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Here's your workspace. Everything below is real data from your account.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => void loadMe({ forceRefresh: true })}>
          Refresh
        </Button>
      </div>

      {agencyQ.isError && (
        <PageError message="Could not load your agency." onRetry={() => void agencyQ.refetch()} />
      )}

      {/* onboarding checklist — real progress */}
      <Card className="mb-6">
        <CardTitle className="mb-4 flex items-center gap-2">
          <CheckCircle2 className="h-5 w-5 text-brand-600" aria-hidden /> Onboarding checklist
        </CardTitle>
        <ul className="space-y-3">
          {steps.map((s) => (
            <li key={s.title} className="flex items-start gap-3">
              {s.done ? (
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" aria-hidden />
              ) : (
                <Circle className="mt-0.5 h-5 w-5 shrink-0 text-slate-300 dark:text-slate-600" aria-hidden />
              )}
              <div>
                <p
                  className={`text-sm font-medium ${s.done ? "text-slate-400 line-through" : "text-slate-800 dark:text-slate-200"}`}
                >
                  {"to" in s && s.to && !s.done ? (
                    <Link to={s.to} className="text-brand-700 underline dark:text-brand-300">
                      {s.title}
                    </Link>
                  ) : (
                    s.title
                  )}
                  {"soon" in s && s.soon && (
                    <Badge variant="neutral" className="ml-2">
                      next phase
                    </Badge>
                  )}
                </p>
                <p className="text-xs text-slate-500">{s.detail}</p>
              </div>
            </li>
          ))}
        </ul>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <InvitePanel />

        <Card>
          <div className="flex items-center gap-2">
            <Users className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
            <CardTitle>Your team</CardTitle>
          </div>
          <CardDescription>
            {employeesQ.data ? `${employeesQ.data.items.length} member(s)` : "Loading…"}
          </CardDescription>
          <div className="mt-4">
            {employeesQ.isLoading ? (
              <LoadingBlock label="Loading team…" />
            ) : employeesQ.isError ? (
              <PageError
                message="Could not load your team."
                onRetry={() => void employeesQ.refetch()}
              />
            ) : (
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {employeesQ.data!.items.map((u) => (
                  <li key={u.uid} className="flex items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-200">
                        {u.displayName || u.email}
                      </p>
                      <p className="truncate text-xs text-slate-500">
                        {u.jobTitle || "—"} · {u.email}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <Badge variant={u.role === "agencyAdmin" ? "default" : "neutral"}>
                        {u.role === "agencyAdmin" ? "Owner" : "Employee"}
                      </Badge>
                      {u.status === "disabled" && <Badge variant="danger">disabled</Badge>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>

      <OverviewCommandCenter />

      <div className="mt-2">
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">
          Modules
        </h2>
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          <Link to={ROUTES.adminClients} className="card flex h-full flex-col justify-between p-6 hover:border-brand-300 dark:hover:border-brand-700">
            <div>
              <h3 className="font-semibold text-slate-800 dark:text-slate-200">Clients</h3>
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
                Add clients, brand kits, assigned teams and Live Links.
              </p>
            </div>
            <span className="mt-4 text-sm font-semibold text-brand-700 dark:text-brand-300">Open →</span>
          </Link>
          <Link to={ROUTES.adminServices} className="card flex h-full flex-col justify-between p-6 hover:border-brand-300 dark:hover:border-brand-700">
            <div>
              <h3 className="font-semibold text-slate-800 dark:text-slate-200">Services</h3>
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
                Your catalogue with rates — feeds tasks and reports.
              </p>
            </div>
            <span className="mt-4 text-sm font-semibold text-brand-700 dark:text-brand-300">Open →</span>
          </Link>
          <Link to={ROUTES.adminTasks} className="card flex h-full flex-col justify-between p-6 hover:border-brand-300 dark:hover:border-brand-700">
            <div>
              <h3 className="font-semibold text-slate-800 dark:text-slate-200">Tasks & Kanban</h3>
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
                Drag-and-drop boards, statuses, revisions and checklists.
              </p>
            </div>
            <span className="mt-4 text-sm font-semibold text-brand-700 dark:text-brand-300">Open →</span>
          </Link>
          <Link to={ROUTES.adminApprovals} className="card flex h-full flex-col justify-between p-6 hover:border-brand-300 dark:hover:border-brand-700">
            <div>
              <h3 className="font-semibold text-slate-800 dark:text-slate-200">Approvals tracker</h3>
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
                Log what went to clients, record responses and copy reminders.
              </p>
            </div>
            <span className="mt-4 text-sm font-semibold text-brand-700 dark:text-brand-300">Open →</span>
          </Link>
          <Link to={ROUTES.adminMetrics} className="card flex h-full flex-col justify-between p-6 hover:border-brand-300 dark:hover:border-brand-700">
            <div>
              <h3 className="font-semibold text-slate-800 dark:text-slate-200">Performance & CSV import</h3>
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
                Ad, website, SEO and social metrics with import previews.
              </p>
            </div>
            <span className="mt-4 text-sm font-semibold text-brand-700 dark:text-brand-300">Open →</span>
          </Link>
          <Link to={ROUTES.adminFinance} className="card flex h-full flex-col justify-between p-6 hover:border-brand-300 dark:hover:border-brand-700">
            <div>
              <h3 className="font-semibold text-slate-800 dark:text-slate-200">Finance</h3>
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
                Invoices, payment reminders, retainers and profitability.
              </p>
            </div>
            <span className="mt-4 text-sm font-semibold text-brand-700 dark:text-brand-300">Open →</span>
          </Link>
          <Link to={ROUTES.adminReports} className="card flex h-full flex-col justify-between p-6 hover:border-brand-300 dark:hover:border-brand-700">
            <div>
              <h3 className="font-semibold text-slate-800 dark:text-slate-200">Reports</h3>
              <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
                Monthly client reports, print/PDF view and weekly team summaries.
              </p>
            </div>
            <span className="mt-4 text-sm font-semibold text-brand-700 dark:text-brand-300">Open →</span>
          </Link>
        </div>
      </div>
    </DashboardShell>
  );
}
