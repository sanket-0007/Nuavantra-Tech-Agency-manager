import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Copy,
  FileDown,
  Plus,
  RefreshCw,
  Trash2,
  TrendingUp,
  Wallet
} from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, api } from "@/lib/api";
import { downloadCsv, toCsv } from "@/lib/csv";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { AdminNav } from "@/components/shell/AdminNav";
import { useAuth } from "@/hooks/useAuth";
import type { Paged } from "@/lib/types";

/* ------------------------------------------------------------------ types */

interface InvoiceRow {
  id: string;
  clientId: string;
  amount: number;
  issueDate: string;
  dueDate: string;
  status: "draft" | "sent" | "paid" | "overdue";
  storedStatus: "draft" | "sent" | "paid";
  notes: string;
  paidAt: string | null;
  createdAt: string;
  updatedAt: string;
}

interface ReminderRow extends InvoiceRow {
  clientName: string | null;
  kind: "overdue" | "due_soon";
  message: string;
}

interface ProfitRow {
  clientId: string;
  name: string;
  status: string;
  retainerMonthly: number;
  hours: number;
  cost: number;
  profit: number;
  marginPct: number | null;
}

interface Profitability {
  month: string;
  dateFrom: string;
  dateTo: string;
  clients: ProfitRow[];
  totals: {
    retainer: number;
    cost: number;
    profit: number;
    marginPct: number | null;
  };
}

interface RetainerRow {
  clientId: string;
  name: string;
  status: string;
  retainerMonthly: number;
}

type Tab = "invoices" | "reminders" | "profitability" | "retainers";

const TABS: { key: Tab; label: string; icon: typeof Wallet }[] = [
  { key: "invoices", label: "Invoices", icon: ClipboardList },
  { key: "reminders", label: "Reminders", icon: AlertTriangle },
  { key: "profitability", label: "Profitability", icon: TrendingUp },
  { key: "retainers", label: "Retainers", icon: Wallet }
];

const STATUS_VARIANT: Record<string, "neutral" | "default" | "success" | "warning" | "danger"> = {
  draft: "neutral",
  sent: "default",
  paid: "success",
  overdue: "danger"
};

function money(value: number): string {
  return value.toLocaleString(undefined, {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2
  });
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

/* --------------------------------------------------------------- invoices */

function InvoiceForm({
  clientOptions,
  onDone
}: {
  clientOptions: { id: string; name: string }[];
  onDone: () => void;
}) {
  const queryClient = useQueryClient();
  const [clientId, setClientId] = useState(clientOptions[0]?.id ?? "");
  const [amount, setAmount] = useState("");
  const [issueDate, setIssueDate] = useState(new Date().toISOString().slice(0, 10));
  const [dueDate, setDueDate] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: () =>
      api<InvoiceRow>("/finance/invoices", {
        method: "POST",
        body: {
          clientId,
          amount: Number(amount),
          issueDate,
          dueDate: dueDate || issueDate,
          status: "draft",
          notes
        }
      }),
    onSuccess: () => {
      setError(null);
      setAmount("");
      setNotes("");
      void queryClient.invalidateQueries({ queryKey: ["finance", "invoices"] });
      onDone();
    },
    onError: (e) => setError(errorText(e, "Could not create invoice."))
  });

  if (clientOptions.length === 0) {
    return (
      <p className="text-sm text-slate-500">
        Add a client first — invoices are raised against client accounts.
      </p>
    );
  }

  return (
    <form
      className="mt-4 grid gap-3 sm:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (clientId && Number(amount) > 0 && issueDate) create.mutate();
      }}
      data-testid="invoice-form"
    >
      {error && (
        <Alert variant="error" className="sm:col-span-2">
          {error}
        </Alert>
      )}
      <div>
        <Label htmlFor="inv-client">Client</Label>
        <select
          id="inv-client"
          value={clientId}
          onChange={(e) => setClientId(e.target.value)}
          className="mt-1 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          {clientOptions.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>
      <div>
        <Label htmlFor="inv-amount">Amount (USD)</Label>
        <Input
          id="inv-amount"
          type="number"
          min="0.01"
          step="0.01"
          required
          placeholder="1500.00"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          className="mt-1"
        />
      </div>
      <div>
        <Label htmlFor="inv-issue">Issue date</Label>
        <Input
          id="inv-issue"
          type="date"
          required
          value={issueDate}
          onChange={(e) => setIssueDate(e.target.value)}
          className="mt-1"
        />
      </div>
      <div>
        <Label htmlFor="inv-due">Due date</Label>
        <Input
          id="inv-due"
          type="date"
          required
          value={dueDate}
          onChange={(e) => setDueDate(e.target.value)}
          className="mt-1"
        />
      </div>
      <div className="sm:col-span-2">
        <Label htmlFor="inv-notes">Notes</Label>
        <Input
          id="inv-notes"
          placeholder="December retainer — Meta ads"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          className="mt-1"
        />
      </div>
      <div className="sm:col-span-2">
        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? "Creating…" : "Create draft invoice"}
        </Button>
      </div>
    </form>
  );
}

function InvoicesTab({ clientOptions }: { clientOptions: { id: string; name: string }[] }) {
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<"all" | InvoiceRow["status"]>("all");
  const [showForm, setShowForm] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const invoicesQ = useQuery({
    queryKey: ["finance", "invoices"],
    queryFn: () => api<Paged<InvoiceRow>>("/finance/invoices?limit=100")
  });

  const advance = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      api<InvoiceRow>(`/finance/invoices/${id}`, { method: "PATCH", body: { status } }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["finance", "invoices"] });
      void queryClient.invalidateQueries({ queryKey: ["finance", "reminders"] });
    },
    onError: (e) => setError(errorText(e, "Could not update invoice."))
  });

  const remove = useMutation({
    mutationFn: (id: string) => api(`/finance/invoices/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["finance", "invoices"] });
    },
    onError: (e) => setError(errorText(e, "Could not delete invoice."))
  });

  if (invoicesQ.isLoading) return <LoadingBlock label="Loading invoices…" />;
  if (invoicesQ.isError) {
    return (
      <PageError
        message={
          invoicesQ.error instanceof ApiError
            ? `Couldn't load invoices: ${invoicesQ.error.message}`
            : "Couldn't load invoices — unknown error."
        }
        onRetry={() => void invoicesQ.refetch()}
      />
    );
  }

  const nameOf = (id: string) =>
    clientOptions.find((c) => c.id === id)?.name ?? "Unknown client";
  const rows = (invoicesQ.data?.items ?? []).filter(
    (i) => filter === "all" || i.status === filter
  );
  const counts = (invoicesQ.data?.items ?? []).reduce<Record<string, number>>(
    (acc, i) => ({ ...acc, [i.status]: (acc[i.status] ?? 0) + 1 }),
    {}
  );

  return (
    <div data-testid="invoices-tab">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter invoices">
          {(["all", "draft", "sent", "overdue", "paid"] as const).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`rounded-full px-3 py-1.5 text-xs font-medium capitalize focus-ring ${
                filter === key
                  ? "bg-brand-600 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
              }`}
            >
              {key}
              {key !== "all" && counts[key] ? ` (${counts[key]})` : ""}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <Button
            size="sm"
            variant="secondary"
            data-testid="export-invoices-csv"
            onClick={() => {
              const all = invoicesQ.data?.items ?? [];
              downloadCsv(
                "invoices.csv",
                toCsv(
                  ["Client", "Amount", "Issue date", "Due date", "Status", "Notes"],
                  all.map((i) => [
                    nameOf(i.clientId),
                    i.amount,
                    i.issueDate,
                    i.dueDate,
                    i.status,
                    i.notes
                  ])
                )
              );
            }}
          >
            <FileDown className="h-3.5 w-3.5" /> CSV
          </Button>
          <Button size="sm" onClick={() => setShowForm((v) => !v)}>
            <Plus className="h-4 w-4" /> {showForm ? "Close" : "New invoice"}
          </Button>
        </div>
      </div>

      {showForm && (
        <Card className="mt-3">
          <CardTitle className="text-sm">New invoice</CardTitle>
          <InvoiceForm clientOptions={clientOptions} onDone={() => setShowForm(false)} />
        </Card>
      )}

      {error && (
        <Alert variant="error" className="mt-3">
          {error}
        </Alert>
      )}

      {rows.length === 0 ? (
        <p className="py-10 text-center text-sm text-slate-500">
          No {filter === "all" ? "" : `${filter} `}invoices yet.
        </p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
          {rows.map((inv) => (
            <li
              key={inv.id}
              className="flex flex-wrap items-center justify-between gap-3 py-3"
              data-testid="invoice-row"
            >
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-200">
                  {nameOf(inv.clientId)}{" "}
                  <Badge variant={STATUS_VARIANT[inv.status] ?? "neutral"}>
                    {inv.status}
                  </Badge>
                </p>
                <p className="truncate text-xs text-slate-500">
                  due {inv.dueDate} · issued {inv.issueDate}
                  {inv.notes ? ` · ${inv.notes}` : ""}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <span className="text-sm font-semibold tabular-nums text-slate-900 dark:text-white">
                  {money(inv.amount)}
                </span>
                {inv.status === "draft" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => advance.mutate({ id: inv.id, status: "sent" })}
                    disabled={advance.isPending}
                  >
                    Mark sent
                  </Button>
                )}
                {(inv.status === "sent" || inv.status === "overdue") && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => advance.mutate({ id: inv.id, status: "paid" })}
                    disabled={advance.isPending}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Paid
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label={`Delete invoice for ${nameOf(inv.clientId)}`}
                  onClick={() => {
                    if (window.confirm("Delete this invoice?")) remove.mutate(inv.id);
                  }}
                  disabled={remove.isPending}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/* --------------------------------------------------------------- reminders */

function RemindersTab() {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const remindersQ = useQuery({
    queryKey: ["finance", "reminders"],
    queryFn: () => api<{ items: ReminderRow[] }>("/finance/reminders")
  });

  if (remindersQ.isLoading) return <LoadingBlock label="Loading reminders…" />;
  if (remindersQ.isError) {
    return (
      <PageError
        message={
          remindersQ.error instanceof ApiError
            ? `Couldn't load reminders: ${remindersQ.error.message}`
            : "Couldn't load reminders — unknown error."
        }
        onRetry={() => void remindersQ.refetch()}
      />
    );
  }

  const items = remindersQ.data?.items ?? [];

  if (items.length === 0) {
    return (
      <div className="py-10 text-center" data-testid="reminders-empty">
        <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-500" aria-hidden />
        <p className="mt-2 text-sm font-medium text-slate-700 dark:text-slate-300">
          Nothing to chase — no overdue or soon-due invoices.
        </p>
      </div>
    );
  }

  return (
    <ul className="space-y-3" data-testid="reminders-list">
      {items.map((r) => (
        <li key={r.id} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
              {r.clientName ?? "Unknown client"}{" "}
              <Badge variant={r.kind === "overdue" ? "danger" : "warning"}>
                {r.kind === "overdue" ? "overdue" : "due soon"}
              </Badge>
            </p>
            <span className="text-sm font-bold tabular-nums">{money(r.amount)}</span>
          </div>
          <p className="mt-1 text-xs text-slate-500">due {r.dueDate}</p>
          <p
            className="mt-2 rounded-lg bg-slate-50 p-3 text-sm text-slate-600 dark:bg-slate-900 dark:text-slate-300"
            data-testid={`reminder-message-${r.id}`}
          >
            {r.message}
          </p>
          <Button
            size="sm"
            variant="secondary"
            className="mt-2"
            onClick={() => {
              void navigator.clipboard?.writeText(r.message);
              setCopiedId(r.id);
              setTimeout(() => setCopiedId(null), 2000);
            }}
          >
            <Copy className="h-3.5 w-3.5" />
            {copiedId === r.id ? "Copied!" : "Copy message"}
          </Button>
        </li>
      ))}
    </ul>
  );
}

/* ----------------------------------------------------------- profitability */

function ProfitabilityTab() {
  const now = new Date();
  const defaultMonth = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  const [month, setMonth] = useState(defaultMonth);

  const profitQ = useQuery({
    queryKey: ["finance", "profitability", month],
    queryFn: () => api<Profitability>(`/finance/profitability?month=${month}`)
  });

  if (profitQ.isLoading) return <LoadingBlock label="Loading profitability…" />;
  if (profitQ.isError) {
    return (
      <PageError
        message={
          profitQ.error instanceof ApiError
            ? `Couldn't load profitability: ${profitQ.error.message}`
            : "Couldn't load profitability — unknown error."
        }
        onRetry={() => void profitQ.refetch()}
      />
    );
  }

  const data = profitQ.data!;

  return (
    <div data-testid="profitability-tab">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Label htmlFor="profit-month">Month</Label>
          <Input
            id="profit-month"
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            className="mt-1 w-40"
          />
        </div>
        <div className="text-right">
          <Button
            size="sm"
            variant="secondary"
            className="mb-1"
            data-testid="export-profit-csv"
            onClick={() => {
              downloadCsv(
                `profitability-${month}.csv`,
                toCsv(
                  ["Client", "Retainer", "Hours", "Cost", "Profit", "Margin %"],
                  data.clients.map((r) => [
                    r.name,
                    r.retainerMonthly,
                    r.hours,
                    r.cost,
                    r.profit,
                    r.marginPct ?? ""
                  ])
                )
              );
            }}
          >
            <FileDown className="h-3.5 w-3.5" /> CSV
          </Button>
          <p className="text-xs uppercase tracking-wide text-slate-500">Agency total</p>
          <p
            className={`text-lg font-bold tabular-nums ${
              data.totals.profit < 0 ? "text-rose-600" : "text-emerald-600"
            }`}
          >
            {money(data.totals.profit)}
          </p>
          <p className="text-xs text-slate-500">
            {money(data.totals.retainer)} retainer − {money(data.totals.cost)} cost
            {data.totals.marginPct != null && ` · ${data.totals.marginPct}% margin`}
          </p>
        </div>
      </div>

      {data.clients.length === 0 ? (
        <p className="py-10 text-center text-sm text-slate-500">No clients to compare yet.</p>
      ) : (
        <>
          {/* desktop table */}
          <table className="mt-4 hidden w-full text-sm md:table">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-3">Client</th>
                <th className="py-2 pr-3 text-right">Retainer</th>
                <th className="py-2 pr-3 text-right">Hours</th>
                <th className="py-2 pr-3 text-right">Cost</th>
                <th className="py-2 pr-3 text-right">Profit</th>
                <th className="py-2 text-right">Margin</th>
              </tr>
            </thead>
            <tbody>
              {data.clients.map((row) => (
                <tr
                  key={row.clientId}
                  className="border-b border-slate-100 dark:border-slate-800/60"
                  data-testid="profit-row"
                >
                  <td className="py-2.5 pr-3 font-medium text-slate-800 dark:text-slate-200">
                    {row.name}
                  </td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">
                    {money(row.retainerMonthly)}
                  </td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{row.hours}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{money(row.cost)}</td>
                  <td
                    className={`py-2.5 pr-3 text-right font-semibold tabular-nums ${
                      row.profit < 0 ? "text-rose-600" : "text-slate-800 dark:text-slate-200"
                    }`}
                  >
                    {money(row.profit)}
                  </td>
                  <td className="py-2.5 text-right tabular-nums text-slate-500">
                    {row.marginPct == null ? "—" : `${row.marginPct}%`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {/* mobile cards */}
          <ul className="mt-4 space-y-3 md:hidden">
            {data.clients.map((row) => (
              <li
                key={row.clientId}
                className="rounded-xl border border-slate-200 p-4 dark:border-slate-800"
                data-testid="profit-card"
              >
                <div className="flex items-center justify-between">
                  <p className="text-sm font-semibold">{row.name}</p>
                  <p
                    className={`text-sm font-bold tabular-nums ${
                      row.profit < 0 ? "text-rose-600" : "text-emerald-600"
                    }`}
                  >
                    {money(row.profit)}
                  </p>
                </div>
                <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-slate-500">
                  <dt>Retainer</dt>
                  <dd className="text-right tabular-nums">{money(row.retainerMonthly)}</dd>
                  <dt>Hours</dt>
                  <dd className="text-right tabular-nums">{row.hours}</dd>
                  <dt>Cost</dt>
                  <dd className="text-right tabular-nums">{money(row.cost)}</dd>
                  <dt>Margin</dt>
                  <dd className="text-right tabular-nums">
                    {row.marginPct == null ? "—" : `${row.marginPct}%`}
                  </dd>
                </dl>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

/* --------------------------------------------------------------- retainers */

function RetainersTab() {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);

  const retainersQ = useQuery({
    queryKey: ["finance", "retainers"],
    queryFn: () => api<{ items: RetainerRow[] }>("/finance/retainers")
  });

  const save = useMutation({
    mutationFn: ({ clientId, value }: { clientId: string; value: number }) =>
      api(`/finance/clients/${clientId}/retainer`, {
        method: "PATCH",
        body: { retainerMonthly: value }
      }),
    onSuccess: () => {
      setError(null);
      setEditing(null);
      void queryClient.invalidateQueries({ queryKey: ["finance", "retainers"] });
      void queryClient.invalidateQueries({ queryKey: ["finance", "profitability"] });
    },
    onError: (e) => setError(errorText(e, "Could not save retainer."))
  });

  if (retainersQ.isLoading) return <LoadingBlock label="Loading retainers…" />;
  if (retainersQ.isError) {
    return (
      <PageError
        message={
          retainersQ.error instanceof ApiError
            ? `Couldn't load retainers: ${retainersQ.error.message}`
            : "Couldn't load retainers — unknown error."
        }
        onRetry={() => void retainersQ.refetch()}
      />
    );
  }

  const items = retainersQ.data?.items ?? [];

  return (
    <div data-testid="retainers-tab">
      {error && (
        <Alert variant="error" className="mb-3">
          {error}
        </Alert>
      )}
      {items.length === 0 ? (
        <p className="py-10 text-center text-sm text-slate-500">No clients yet.</p>
      ) : (
        <ul className="divide-y divide-slate-100 dark:divide-slate-800">
          {items.map((r) => (
            <li key={r.clientId} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-200">
                  {r.name}
                </p>
                <p className="text-xs capitalize text-slate-500">{r.status}</p>
              </div>
              {editing === r.clientId ? (
                <form
                  className="flex items-center gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    const value = Number(draft);
                    if (value >= 0) save.mutate({ clientId: r.clientId, value });
                  }}
                >
                  <Input
                    type="number"
                    min="0"
                    step="0.01"
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    className="h-10 w-32"
                    autoFocus
                    aria-label={`Monthly retainer for ${r.name}`}
                  />
                  <Button size="sm" type="submit" disabled={save.isPending}>
                    Save
                  </Button>
                  <Button size="sm" variant="ghost" type="button" onClick={() => setEditing(null)}>
                    Cancel
                  </Button>
                </form>
              ) : (
                <div className="flex items-center gap-3">
                  <span className="text-sm font-semibold tabular-nums">
                    {r.retainerMonthly > 0 ? `${money(r.retainerMonthly)}/mo` : "—"}
                  </span>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => {
                      setEditing(r.clientId);
                      setDraft(String(r.retainerMonthly));
                    }}
                  >
                    Edit
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------- page */

export default function FinancePage() {
  const { me } = useAuth();
  const [tab, setTab] = useState<Tab>("invoices");

  const clientsQ = useQuery({
    queryKey: ["clients"],
    queryFn: () => api<Paged<{ id: string; name: string }>>("/clients?limit=100")
  });

  const clientOptions = clientsQ.data?.items ?? [];
  const active = TABS.find((t) => t.key === tab)!;

  return (
    <DashboardShell workspaceLabel={me?.agency?.name || "Finance"}>
      <AdminNav />
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Finance</h1>
          <p className="mt-1 text-sm text-slate-500">
            Invoices, payment reminders, retainers and profitability — real numbers from your
            agency's data.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => window.location.reload()}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </Button>
      </div>

      <div
        className="mb-4 flex gap-1 overflow-x-auto border-b border-slate-200 pb-px dark:border-slate-800"
        role="tablist"
        aria-label="Finance sections"
      >
        {TABS.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            type="button"
            onClick={() => setTab(key)}
            className={`flex shrink-0 items-center gap-2 rounded-t-lg px-4 py-2.5 text-sm font-medium focus-ring ${
              tab === key
                ? "border-b-2 border-brand-600 text-brand-700 dark:border-brand-400 dark:text-brand-300"
                : "text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200"
            }`}
          >
            <Icon className="h-4 w-4" aria-hidden />
            {label}
          </button>
        ))}
      </div>

      <Card>
        <div className="flex items-center gap-2">
          <active.icon className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
          <CardTitle>{active.label}</CardTitle>
        </div>
        <CardDescription>
          {tab === "invoices" && "Draft → sent → paid, with overdue derived from due dates."}
          {tab === "reminders" && "Copy-ready messages for overdue and soon-due invoices."}
          {tab === "profitability" && "Retainer vs logged hours × employee cost rate."}
          {tab === "retainers" && "Monthly retainer per client — feeds profitability."}
        </CardDescription>
        <div className="mt-4">
          {tab === "invoices" && <InvoicesTab clientOptions={clientOptions} />}
          {tab === "reminders" && <RemindersTab />}
          {tab === "profitability" && <ProfitabilityTab />}
          {tab === "retainers" && <RetainersTab />}
        </div>
      </Card>
    </DashboardShell>
  );
}
