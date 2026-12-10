import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, Check, CheckCircle2, Copy, Plus, X, XCircle } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { AdminNav } from "@/components/shell/AdminNav";
import { api, ApiError } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type {
  Approval,
  ApprovalChannel,
  ApprovalResponse,
  ApprovalStats,
  Client,
  Paged,
  Task
} from "@/lib/types";

const CHANNELS: { value: ApprovalChannel; label: string }[] = [
  { value: "email", label: "Email" },
  { value: "whatsapp", label: "WhatsApp" },
  { value: "slack", label: "Slack" },
  { value: "meeting", label: "Meeting" },
  { value: "other", label: "Other" }
];

const RESPONSES: { value: Exclude<ApprovalResponse, "pending">; label: string }[] = [
  { value: "approved", label: "Approved" },
  { value: "changes_requested", label: "Changes Requested" },
  { value: "no_response", label: "No response" }
];

const RESPONSE_VARIANT: Record<ApprovalResponse, "default" | "success" | "warning" | "neutral"> = {
  pending: "warning",
  approved: "success",
  changes_requested: "default",
  no_response: "neutral"
};

interface LogFormState {
  title: string;
  clientId: string;
  taskId: string;
  channel: ApprovalChannel;
  sentAt: string;
}

const EMPTY_FORM: LogFormState = {
  title: "",
  clientId: "",
  taskId: "",
  channel: "email",
  sentAt: new Date().toISOString().slice(0, 10)
};

function LogApprovalForm({
  clients,
  tasks,
  onLogged,
  onCancel
}: {
  clients: Client[];
  tasks: Task[];
  onLogged: () => void;
  onCancel: () => void;
}) {
  const [form, setForm] = useState<LogFormState>(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);
  // Tasks are agency-wide; when a client is chosen we narrow to that client's
  // tasks if the task payload carries a clientId, otherwise show all.
  const clientTasks = useMemo(() => {
    if (!form.clientId) return tasks;
    const own = tasks.filter((t) => (t as { clientId?: string }).clientId === form.clientId);
    return own.length > 0 ? own : tasks;
  }, [tasks, form.clientId]);

  const mutation = useMutation({
    mutationFn: () =>
      api<Approval>("/approvals", {
        method: "POST",
        body: {
          title: form.title.trim(),
          clientId: form.clientId,
          taskId: form.taskId || null,
          channel: form.channel,
          sentAt: new Date(form.sentAt + "T12:00:00").toISOString()
        }
      }),
    onSuccess: () => {
      setForm(EMPTY_FORM);
      setError(null);
      onLogged();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  return (
    <Card className="p-6" data-testid="log-approval-form">
      <CardTitle>Log sent-to-client</CardTitle>
      <CardDescription className="mt-1">
        Record what you sent, when, and through which channel.
      </CardDescription>
      <form
        className="mt-4 grid gap-4 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (!form.title.trim() || !form.clientId) {
            setError("Title and client are required.");
            return;
          }
          mutation.mutate();
        }}
      >
        <div className="sm:col-span-2">
          <Label htmlFor="appr-title">What was sent</Label>
          <Input
            id="appr-title"
            data-testid="approval-title"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            placeholder="Homepage design v2"
            maxLength={300}
            required
          />
        </div>
        <div>
          <Label htmlFor="appr-client">Client</Label>
          <select
            id="appr-client"
            data-testid="approval-client"
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
            value={form.clientId}
            onChange={(e) => setForm({ ...form, clientId: e.target.value, taskId: "" })}
            required
          >
            <option value="">Select client…</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label htmlFor="appr-task">Linked task (optional)</Label>
          <select
            id="appr-task"
            data-testid="approval-task"
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
            value={form.taskId}
            onChange={(e) => setForm({ ...form, taskId: e.target.value })}
          >
            <option value="">No task</option>
            {clientTasks.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title}
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label htmlFor="appr-channel">Channel</Label>
          <select
            id="appr-channel"
            data-testid="approval-channel"
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
            value={form.channel}
            onChange={(e) => setForm({ ...form, channel: e.target.value as ApprovalChannel })}
          >
            {CHANNELS.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label htmlFor="appr-sent">Sent on</Label>
          <Input
            id="appr-sent"
            type="date"
            data-testid="approval-sentAt"
            value={form.sentAt}
            onChange={(e) => setForm({ ...form, sentAt: e.target.value })}
            required
          />
        </div>
        {error && (
          <div className="sm:col-span-2">
            <Alert variant="error">{error}</Alert>
          </div>
        )}
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit" disabled={mutation.isPending} data-testid="approval-submit">
            {mutation.isPending ? "Logging…" : "Log approval"}
          </Button>
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  );
}

function ApprovalRow({
  approval,
  clientName,
  onRespond,
  respondPending,
  copied,
  onCopy
}: {
  approval: Approval;
  clientName: string;
  onRespond: (response: Exclude<ApprovalResponse, "pending">, feedback: string) => void;
  respondPending: boolean;
  copied: boolean;
  onCopy: () => void;
}) {
  const [feedback, setFeedback] = useState("");
  const overdue = approval.response === "pending" && approval.daysWaiting > 3;

  return (
    <div
      className="rounded-xl border border-slate-200 p-4 dark:border-slate-700"
      data-testid="approval-row"
      data-approval-id={approval.id}
      data-response={approval.response}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-medium text-slate-800 dark:text-slate-100">{approval.title}</p>
          <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
            {clientName}
            {approval.sentAt ? ` · sent ${formatDate(approval.sentAt)}` : ""} ·{" "}
            {approval.channel}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={RESPONSE_VARIANT[approval.response]}>
            {approval.response === "changes_requested"
              ? "Changes requested"
              : approval.response === "no_response"
                ? "No response"
                : approval.response.charAt(0).toUpperCase() + approval.response.slice(1)}
          </Badge>
          {approval.response === "pending" && (
            <span
              className={`text-xs font-semibold ${overdue ? "text-rose-600 dark:text-rose-400" : "text-slate-500 dark:text-slate-400"}`}
            >
              {approval.daysWaiting}d waiting
            </span>
          )}
          {approval.turnaroundDays != null && (
            <span className="text-xs text-slate-400 dark:text-slate-500">
              {approval.turnaroundDays}d turnaround
            </span>
          )}
        </div>
      </div>

      {approval.response === "pending" ? (
        <div className="mt-3 space-y-3">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onCopy}
            data-testid={`copy-reminder-${approval.id}`}
          >
            {copied ? <Check size={14} /> : <Copy size={14} />}
            {copied ? "Copied!" : "Copy reminder message"}
          </Button>
          <div className="flex flex-wrap items-end gap-2">
            <div className="grow">
              <Label htmlFor={`fb-${approval.id}`}>Feedback (optional)</Label>
              <Input
                id={`fb-${approval.id}`}
                value={feedback}
                onChange={(e) => setFeedback(e.target.value)}
                placeholder="What did the client say?"
                maxLength={4000}
              />
            </div>
            {RESPONSES.map((r) => (
              <Button
                key={r.value}
                type="button"
                size="sm"
                variant={r.value === "approved" ? "primary" : "secondary"}
                disabled={respondPending}
                onClick={() => onRespond(r.value, feedback)}
                data-testid={`respond-${r.value}-${approval.id}`}
              >
                {r.value === "approved" && <CheckCircle2 size={14} />}
                {r.value === "changes_requested" && <XCircle size={14} />}
                {r.label}
              </Button>
            ))}
          </div>
        </div>
      ) : (
        approval.feedback && (
          <p className="mt-2 rounded-lg bg-slate-50 p-2 text-sm text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
            “{approval.feedback}”
          </p>
        )
      )}
    </div>
  );
}

function StatsCards({ stats }: { stats: ApprovalStats | undefined }) {
  if (!stats) return null;
  const cards: { label: string; value: string; hint?: string }[] = [
    { label: "Pending", value: String(stats.pendingCount) },
    { label: "Waiting > 3 days", value: String(stats.pendingOver3Days) },
    {
      label: "Avg turnaround",
      value: stats.avgTurnaroundDays != null ? `${stats.avgTurnaroundDays}d` : "—",
      hint: stats.maxTurnaroundDays != null ? `max ${stats.maxTurnaroundDays}d` : undefined
    },
    { label: "Longest waiting", value: `${stats.longestPendingDays}d` }
  ];
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="approval-stats">
      {cards.map((c) => (
        <Card key={c.label} className="p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {c.label}
          </p>
          <p className="mt-1 text-2xl font-semibold text-slate-800 dark:text-slate-100">
            {c.value}
          </p>
          {c.hint && <p className="text-xs text-slate-400">{c.hint}</p>}
        </Card>
      ))}
    </div>
  );
}

export function ApprovalsPage() {
  const qc = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [filter, setFilter] = useState<ApprovalResponse | "">("");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const approvalsQuery = useQuery({
    queryKey: ["approvals", filter],
    queryFn: () =>
      api<Paged<Approval>>(
        `/approvals?limit=50${filter ? `&response=${filter}` : ""}`
      )
  });
  const statsQuery = useQuery({
    queryKey: ["approvals", "stats"],
    queryFn: () => api<ApprovalStats>("/approvals/stats")
  });
  const clientsQuery = useQuery({
    queryKey: ["clients", "all"],
    queryFn: () => api<Paged<Client>>("/clients?limit=100")
  });
  const tasksQuery = useQuery({
    queryKey: ["tasks", "all"],
    queryFn: () => api<Paged<Task>>("/tasks?limit=100")
  });

  const clientName = (id: string) =>
    clientsQuery.data?.items.find((c) => c.id === id)?.name ?? "Unknown client";

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["approvals"] });
  };

  const respondMutation = useMutation({
    mutationFn: ({
      id,
      response,
      feedback
    }: {
      id: string;
      response: Exclude<ApprovalResponse, "pending">;
      feedback: string;
    }) =>
      api<Approval & { taskMovedTo: string | null }>(`/approvals/${id}`, {
        method: "PATCH",
        body: { response, feedback }
      }),
    onSuccess: invalidate
  });

  const copyReminder = async (a: Approval) => {
    const res = await api<{ message: string }>(`/approvals/${a.id}/reminder`);
    try {
      await navigator.clipboard.writeText(res.message);
    } catch {
      // Clipboard blocked (http/insecure): select-free fallback
      const ta = document.createElement("textarea");
      ta.value = res.message;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    setCopiedId(a.id);
    window.setTimeout(() => setCopiedId(null), 2000);
  };

  if (approvalsQuery.isLoading) return <LoadingBlock />;
  if (approvalsQuery.isError) {
    return (
      <PageError
        message={
          approvalsQuery.error instanceof ApiError
            ? `Couldn't load approvals: ${approvalsQuery.error.message}`
            : "Couldn't load approvals — unknown error."
        }
        onRetry={() => void approvalsQuery.refetch()}
      />
    );
  }

  const approvals = approvalsQuery.data?.items ?? [];

  return (
    <DashboardShell workspaceLabel="Approvals">
      <AdminNav />
      <div className="mx-auto w-full max-w-5xl space-y-5 px-4 pb-16 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold text-slate-800 dark:text-slate-100">
              Approvals tracker
            </h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              What went to clients, what came back, and how long it took.
            </p>
          </div>
          <Button onClick={() => setShowForm((v) => !v)} data-testid="toggle-log-form">
            {showForm ? <X size={16} /> : <Plus size={16} />}
            {showForm ? "Close" : "Log sent-to-client"}
          </Button>
        </div>

        <StatsCards stats={statsQuery.data} />

        {showForm && (
          <LogApprovalForm
            clients={clientsQuery.data?.items ?? []}
            tasks={tasksQuery.data?.items ?? []}
            onLogged={() => {
              invalidate();
              setShowForm(false);
            }}
            onCancel={() => setShowForm(false)}
          />
        )}

        <div className="flex flex-wrap gap-2" data-testid="approval-filters">
          {(["", "pending", "approved", "changes_requested", "no_response"] as const).map((f) => (
            <button
              key={f || "all"}
              type="button"
              onClick={() => setFilter(f)}
              className={`rounded-full px-3 py-1 text-sm font-medium ${
                filter === f
                  ? "bg-brand-600 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
              }`}
              data-testid={`filter-${f || "all"}`}
            >
              {f === ""
                ? "All"
                : f === "changes_requested"
                  ? "Changes requested"
                  : f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>

        {approvals.length === 0 ? (
          <Card className="flex flex-col items-center gap-3 p-10 text-center">
            <BellRing className="text-slate-300 dark:text-slate-600" size={28} />
            <div>
              <CardTitle>Nothing logged yet</CardTitle>
              <CardDescription className="mt-1">
                Log what you sent to a client to start tracking responses.
              </CardDescription>
            </div>
            <Button onClick={() => setShowForm(true)}>Log first approval</Button>
          </Card>
        ) : (
          <div className="space-y-3" data-testid="approval-list">
            {approvals.map((a) => (
              <ApprovalRow
                key={a.id}
                approval={a}
                clientName={clientName(a.clientId)}
                copied={copiedId === a.id}
                onCopy={() => void copyReminder(a)}
                respondPending={
                  respondMutation.isPending && respondMutation.variables?.id === a.id
                }
                onRespond={(response, feedback) =>
                  respondMutation.mutate({ id: a.id, response, feedback })
                }
              />
            ))}
          </div>
        )}
      </div>
    </DashboardShell>
  );
}

export default ApprovalsPage;
