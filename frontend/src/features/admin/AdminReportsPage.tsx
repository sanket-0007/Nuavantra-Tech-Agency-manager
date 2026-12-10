import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ClipboardList, FileDown, FileText, MessageSquare, Printer, Users } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { AdminNav } from "@/components/shell/AdminNav";
import { api, ApiError } from "@/lib/api";
import { downloadCsv, toCsv } from "@/lib/csv";
import { Input } from "@/components/ui/input";
import type { DailyReport, Paged, TimeEntry } from "@/lib/types";

function ReviewBox({
  report,
  onReviewed
}: {
  report: DailyReport;
  onReviewed: () => void;
}) {
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);

  const review = useMutation({
    mutationFn: () =>
      api<DailyReport>(`/daily-reports/${report.id}/review`, {
        method: "POST",
        body: { comment: comment.trim() }
      }),
    onSuccess: () => {
      setComment("");
      setError(null);
      onReviewed();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  if (report.status === "reviewed") {
    return (
      <div
        className="mt-3 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
        data-testid={`reviewed-${report.id}`}
      >
        <p className="font-semibold">Your review</p>
        <p className="mt-1 whitespace-pre-wrap">{report.reviewComment}</p>
      </div>
    );
  }

  return (
    <form
      className="mt-3 space-y-2"
      data-testid={`review-form-${report.id}`}
      onSubmit={(e) => {
        e.preventDefault();
        if (!comment.trim()) {
          setError("Write a comment first.");
          return;
        }
        review.mutate();
      }}
    >
      <Label htmlFor={`rc-${report.id}`}>Review comment</Label>
      <textarea
        id={`rc-${report.id}`}
        className="min-h-[70px] w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        placeholder="Great work — next time add the metrics you touched."
        maxLength={2000}
      />
      {error && <Alert variant="error">{error}</Alert>}
      <Button
        type="submit"
        size="sm"
        disabled={review.isPending}
        data-testid={`review-submit-${report.id}`}
      >
        <MessageSquare className="h-3.5 w-3.5" aria-hidden />
        {review.isPending ? "Sending…" : "Send review"}
      </Button>
    </form>
  );
}

function DailyReview() {
  const qc = useQueryClient();
  const [authorFilter, setAuthorFilter] = useState("");

  const reportsQuery = useQuery({
    queryKey: ["daily-reports", "all", authorFilter],
    queryFn: () =>
      api<Paged<DailyReport>>(
        `/daily-reports?limit=50${authorFilter ? `&authorUid=${authorFilter}` : ""}`
      )
  });
  const entriesQuery = useQuery({
    queryKey: ["time-entries", "all"],
    queryFn: () => api<Paged<TimeEntry>>("/time-entries?limit=100")
  });
  const employeesQuery = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<Paged<{ uid: string; displayName?: string | null; email: string }>>(
      "/employees"
    )
  });

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["daily-reports"] });
    void qc.invalidateQueries({ queryKey: ["notifications"] });
  };

  if (reportsQuery.isLoading) return <LoadingBlock />;
  if (reportsQuery.isError) {
    return (
      <PageError
        message={
          reportsQuery.error instanceof ApiError
            ? `Couldn't load reports: ${reportsQuery.error.message}`
            : "Couldn't load reports — unknown error."
        }
        onRetry={() => void reportsQuery.refetch()}
      />
    );
  }

  const nameOf = (uid: string) => {
    const emp = employeesQuery.data?.items.find((e) => e.uid === uid);
    return emp?.displayName || emp?.email || uid;
  };

  // time totals per team member (from the full entries list)
  const totals = new Map<string, number>();
  for (const e of entriesQuery.data?.items ?? []) {
    totals.set(e.uid, Math.round(((totals.get(e.uid) ?? 0) + e.hours) * 100) / 100);
  }

  const reports = reportsQuery.data?.items ?? [];

  return (
    <div className="space-y-5">
        {/* team time totals */}
        <Card className="p-4" data-testid="team-time">
          <CardTitle className="flex items-center gap-2 text-sm">
            <Users className="h-4 w-4" aria-hidden /> Time logged (recent entries)
          </CardTitle>
          {totals.size === 0 ? (
            <p className="mt-2 text-sm text-slate-500">No time entries yet.</p>
          ) : (
            <ul className="mt-3 flex flex-wrap gap-3">
              {[...totals.entries()].map(([uid, hours]) => (
                <li
                  key={uid}
                  className="rounded-lg bg-slate-50 px-3 py-2 text-sm dark:bg-slate-800/60"
                >
                  <span className="font-medium text-slate-700 dark:text-slate-200">
                    {nameOf(uid)}
                  </span>
                  <span className="ml-2 text-slate-500">{hours}h</span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        {/* filter by author */}
        <Card className="p-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[220px] flex-1">
              <Label htmlFor="author-filter">Author</Label>
              <select
                id="author-filter"
                data-testid="author-filter"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
                value={authorFilter}
                onChange={(e) => setAuthorFilter(e.target.value)}
              >
                <option value="">Everyone</option>
                {(employeesQuery.data?.items ?? []).map((e) => (
                  <option key={e.uid} value={e.uid}>
                    {e.displayName || e.email}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </Card>

        {/* review queue */}
        {reports.length === 0 ? (
          <Card className="p-8 text-center">
            <CardTitle>No reports yet</CardTitle>
            <CardDescription className="mt-1">
              Employee daily reports will show up here for review.
            </CardDescription>
          </Card>
        ) : (
          <ul className="space-y-4" data-testid="report-list">
            {reports.map((r) => (
              <li key={r.id}>
                <Card className="p-5" data-testid="report-item" data-report-id={r.id}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold text-slate-800 dark:text-slate-100">
                        {nameOf(r.authorUid)}
                      </p>
                      <p className="mt-0.5 text-sm text-slate-500">
                        {r.date}
                        {r.clientId ? ` · client ${r.clientId}` : ""}
                      </p>
                    </div>
                    <Badge variant={r.status === "reviewed" ? "success" : "warning"}>
                      {r.status === "reviewed" ? "Reviewed" : "Awaiting review"}
                    </Badge>
                  </div>
                  <p className="mt-3 whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-200">
                    {r.content}
                  </p>
                  <ReviewBox report={r} onReviewed={invalidate} />
                </Card>
              </li>
            ))}
          </ul>
        )}
    </div>
  );
}

/* --------------------------------------------------- monthly client report */

interface MonthlyReport {
  clientId: string;
  clientName: string;
  month: string;
  dateFrom: string;
  dateTo: string;
  sections: Record<string, Record<string, number>>;
  deliverables: { id: string; title: string; completedAt: string; assigneeUid: string | null }[];
  plan: string;
  generatedAt: string;
}

interface WeeklySummary {
  weekOf: string;
  weekEnd: string;
  generatedAt: string;
  did: { uid: string; name: string; tasks: { id: string; title: string }[] }[];
  inProgress: { uid: string; name: string; tasks: { id: string; title: string }[] }[];
  pending: { uid: string; name: string; tasks: { id: string; title: string }[] }[];
  overdue: { id: string; title: string; dueDate: string | null; priority: string }[];
  next: { id: string; title: string; dueDate: string | null; priority: string }[];
  timeLogged: { uid: string; name: string; hours: number }[];
}

const SECTION_LABELS: Record<string, string> = {
  ads: "Ads",
  website: "Website",
  seo: "SEO",
  social: "Social"
};

const COUNTER_LABELS: Record<string, string> = {
  impressions: "Impressions",
  clicks: "Clicks",
  leads: "Leads",
  spend: "Spend",
  conversions: "Conversions",
  revenue: "Revenue",
  sessions: "Sessions"
};

function fmtCounter(key: string, value: number): string {
  if (key === "spend" || key === "revenue") {
    return value.toLocaleString(undefined, { style: "currency", currency: "USD" });
  }
  return value.toLocaleString();
}

function PrintToolbar({ onExportCsv, csvName }: { onExportCsv: () => void; csvName: string }) {
  return (
    <div className="mb-3 flex flex-wrap gap-2 print:hidden" data-print-hide>
      <Button size="sm" variant="secondary" onClick={() => window.print()} data-testid="save-pdf">
        <Printer className="h-3.5 w-3.5" /> Save as PDF
      </Button>
      <Button size="sm" variant="secondary" onClick={onExportCsv} data-testid={`export-csv-${csvName}`}>
        <FileDown className="h-3.5 w-3.5" /> Export CSV
      </Button>
    </div>
  );
}

function MonthlyReportTab() {
  const qc = useQueryClient();
  const clientsQ = useQuery({
    queryKey: ["clients"],
    queryFn: () => api<Paged<{ id: string; name: string }>>("/clients?limit=100")
  });
  const [clientId, setClientId] = useState("");
  const now = new Date();
  const [month, setMonth] = useState(
    `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`
  );
  const [planDraft, setPlanDraft] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [planError, setPlanError] = useState<string | null>(null);

  const effectiveClientId = clientId || clientsQ.data?.items[0]?.id || "";

  const reportQ = useQuery({
    queryKey: ["reports", "monthly", effectiveClientId, month],
    queryFn: () =>
      api<MonthlyReport>(`/reports/monthly?clientId=${effectiveClientId}&month=${month}`),
    enabled: !!effectiveClientId
  });

  const savePlan = useMutation({
    mutationFn: (plan: string) =>
      api<{ ok: boolean }>("/reports/monthly/plan", {
        method: "PATCH",
        body: { clientId: effectiveClientId, month, plan }
      }),
    onSuccess: () => {
      setSaved(true);
      setPlanError(null);
      setTimeout(() => setSaved(false), 2500);
      void qc.invalidateQueries({ queryKey: ["reports", "monthly"] });
    },
    onError: (e) => setPlanError(e instanceof ApiError ? e.message : "Could not save the plan.")
  });

  if (clientsQ.isLoading) return <LoadingBlock label="Loading clients…" />;
  const clientOptions = clientsQ.data?.items ?? [];
  if (clientOptions.length === 0) {
    return (
      <Card className="p-8 text-center" data-testid="monthly-empty">
        <CardTitle>No clients yet</CardTitle>
        <CardDescription className="mt-1">
          Add a client first — monthly reports are generated per client.
        </CardDescription>
      </Card>
    );
  }

  const report = reportQ.data;
  const plan = planDraft ?? report?.plan ?? "";

  const exportCsv = () => {
    if (!report) return;
    const rows: unknown[][] = [
      [`Monthly client report — ${report.clientName} — ${report.month}`],
      [],
      ["Section", "Metric", "Value"]
    ];
    for (const [key, counters] of Object.entries(report.sections)) {
      for (const [metric, value] of Object.entries(counters)) {
        rows.push([SECTION_LABELS[key] ?? key, COUNTER_LABELS[metric] ?? metric, value]);
      }
    }
    rows.push([], ["Completed deliverables"], ["Title", "Completed", "Assignee"]);
    for (const d of report.deliverables) {
      rows.push([d.title, d.completedAt, d.assigneeUid ?? ""]);
    }
    rows.push([], ["Next-month plan"], [report.plan]);
    downloadCsv(
      `report-${report.clientName}-${report.month}.csv`,
      toCsv(["Field", "Value", "Extra"], rows)
    );
  };

  return (
    <div className="space-y-4" data-testid="monthly-tab">
      <div className="flex flex-wrap items-end gap-3 print:hidden">
        <div className="min-w-[200px] flex-1">
          <Label htmlFor="report-client">Client</Label>
          <select
            id="report-client"
            data-testid="report-client"
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            value={effectiveClientId}
            onChange={(e) => {
              setClientId(e.target.value);
              setPlanDraft(null);
            }}
          >
            {clientOptions.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label htmlFor="report-month">Month</Label>
          <Input
            id="report-month"
            data-testid="report-month"
            type="month"
            value={month}
            onChange={(e) => {
              setMonth(e.target.value);
              setPlanDraft(null);
            }}
            className="mt-1 w-40"
          />
        </div>
      </div>

      {reportQ.isLoading ? (
        <LoadingBlock label="Building report…" />
      ) : reportQ.isError ? (
        <PageError
          message={
            reportQ.error instanceof ApiError
              ? `Couldn't build the report: ${reportQ.error.message}`
              : "Couldn't build the report — unknown error."
          }
          onRetry={() => void reportQ.refetch()}
        />
      ) : report ? (
        <article className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950 print:border-0 print:p-0">
          <header className="mb-4 border-b border-slate-200 pb-3 dark:border-slate-800">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              {report.clientName} — {report.month}
            </h2>
            <p className="text-xs text-slate-500">
              Reporting period {report.dateFrom} → {report.dateTo} · generated{" "}
              {new Date(report.generatedAt).toLocaleString()}
            </p>
          </header>

          <PrintToolbar onExportCsv={exportCsv} csvName="monthly" />

          <div className="grid gap-3 sm:grid-cols-2" data-testid="report-sections">
            {Object.entries(report.sections).map(([key, counters]) => (
              <section key={key} className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900/60">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {SECTION_LABELS[key] ?? key}
                </h3>
                <dl className="mt-2 space-y-1">
                  {Object.entries(counters)
                    .filter(([, v]) => v > 0)
                    .map(([metric, value]) => (
                      <div key={metric} className="flex justify-between text-sm">
                        <dt className="text-slate-500">{COUNTER_LABELS[metric] ?? metric}</dt>
                        <dd className="font-medium tabular-nums text-slate-800 dark:text-slate-200">
                          {fmtCounter(metric, value)}
                        </dd>
                      </div>
                    ))}
                  {Object.values(counters).every((v) => v === 0) && (
                    <p className="text-xs text-slate-400">No data this month.</p>
                  )}
                </dl>
              </section>
            ))}
          </div>

          <section className="mt-4" data-testid="deliverables">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Completed deliverables
            </h3>
            {report.deliverables.length === 0 ? (
              <p className="mt-2 text-sm text-slate-500">Nothing completed this month yet.</p>
            ) : (
              <ul className="mt-2 space-y-1.5">
                {report.deliverables.map((d) => (
                  <li key={d.id} className="flex items-center justify-between text-sm">
                    <span className="text-slate-700 dark:text-slate-300">{d.title}</span>
                    <span className="text-xs text-slate-500">{d.completedAt}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="mt-4" data-testid="plan-section">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Next-month plan
            </h3>
            <textarea
              className="mt-2 min-h-[90px] w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
              value={plan}
              maxLength={5000}
              placeholder="What will you deliver for this client next month?"
              onChange={(e) => setPlanDraft(e.target.value)}
              data-testid="plan-input"
            />
            <div className="mt-2 flex items-center gap-3 print:hidden">
              <Button
                size="sm"
                onClick={() => savePlan.mutate(plan)}
                disabled={savePlan.isPending || planDraft === null}
                data-testid="save-plan"
              >
                {savePlan.isPending ? "Saving…" : "Save plan"}
              </Button>
              {saved && (
                <span className="text-xs font-medium text-emerald-600" data-testid="plan-saved">
                  Saved ✓
                </span>
              )}
              {planError && <span className="text-xs text-rose-600">{planError}</span>}
            </div>
          </section>
        </article>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------- weekly summary */

function WeeklySummaryTab() {
  const weekQ = useQuery({
    queryKey: ["reports", "weekly"],
    queryFn: () => api<WeeklySummary>("/reports/weekly")
  });

  if (weekQ.isLoading) return <LoadingBlock label="Building summary…" />;
  if (weekQ.isError) {
    return (
      <PageError
        message={
          weekQ.error instanceof ApiError
            ? `Couldn't build the summary: ${weekQ.error.message}`
            : "Couldn't build the summary — unknown error."
        }
        onRetry={() => void weekQ.refetch()}
      />
    );
  }
  const week = weekQ.data!;

  const exportCsv = () => {
    const rows: unknown[][] = [
      [`Weekly team summary — ${week.weekOf} → ${week.weekEnd}`],
      [],
      ["Member", "Hours logged", "Completed", "In progress"]
    ];
    const members = new Map<string, { name: string; did: number; wip: number; hours: number }>();
    const ensure = (uid: string, name: string) => {
      let member = members.get(uid);
      if (!member) {
        member = { name, did: 0, wip: 0, hours: 0 };
        members.set(uid, member);
      }
      return member;
    };
    for (const g of week.did) {
      ensure(g.uid, g.name).did = g.tasks.length;
    }
    for (const g of week.inProgress) {
      ensure(g.uid, g.name).wip = g.tasks.length;
    }
    for (const t of week.timeLogged) {
      ensure(t.uid, t.name).hours = t.hours;
    }
    for (const [uid, m] of members) {
      rows.push([m.name || uid, m.hours, m.did, m.wip]);
    }
    rows.push([], ["Overdue"], ["Title", "Due", "Priority"]);
    for (const t of week.overdue) rows.push([t.title, t.dueDate ?? "", t.priority]);
    rows.push([], ["Next up"], ["Title", "Due", "Priority"]);
    for (const t of week.next) rows.push([t.title, t.dueDate ?? "", t.priority]);
    downloadCsv(`weekly-summary-${week.weekOf}.csv`, toCsv(["A", "B", "C", "D"], rows));
  };

  const TaskList = ({
    groups,
    testId,
    empty
  }: {
    groups: WeeklySummary["did"];
    testId: string;
    empty: string;
  }) => {
    const total = groups.reduce((n, g) => n + g.tasks.length, 0);
    if (total === 0) return <p className="mt-2 text-sm text-slate-500">{empty}</p>;
    return (
      <ul className="mt-2 space-y-2" data-testid={testId}>
        {groups.map((g) => (
          <li key={g.uid}>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              {g.name}
            </p>
            <ul className="mt-1 space-y-1">
              {g.tasks.map((t) => (
                <li key={t.id} className="text-sm text-slate-700 dark:text-slate-300">
                  • {t.title}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    );
  };

  return (
    <div className="space-y-4" data-testid="weekly-tab">
      <PrintToolbar onExportCsv={exportCsv} csvName="weekly" />
      <article className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950 print:border-0 print:p-0">
        <header className="mb-4 border-b border-slate-200 pb-3 dark:border-slate-800">
          <h2 className="text-lg font-bold text-slate-900 dark:text-white">
            Weekly team summary
          </h2>
          <p className="text-xs text-slate-500">
            Week of {week.weekOf} → {week.weekEnd} · generated{" "}
            {new Date(week.generatedAt).toLocaleString()}
          </p>
        </header>

        <div className="grid gap-4 sm:grid-cols-2">
          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-emerald-600">
              Done this week
            </h3>
            <TaskList groups={week.did} testId="week-did" empty="Nothing completed yet." />
          </section>
          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-brand-600">
              In progress
            </h3>
            <TaskList groups={week.inProgress} testId="week-wip" empty="Nothing in progress." />
          </section>
          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-amber-600">
              Pending
            </h3>
            <TaskList groups={week.pending} testId="week-pending" empty="Nothing pending." />
          </section>
          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-rose-600">
              Overdue ({week.overdue.length})
            </h3>
            {week.overdue.length === 0 ? (
              <p className="mt-2 text-sm text-slate-500">Nothing overdue 🎉</p>
            ) : (
              <ul className="mt-2 space-y-1" data-testid="week-overdue">
                {week.overdue.map((t) => (
                  <li key={t.id} className="text-sm text-slate-700 dark:text-slate-300">
                    • {t.title}{" "}
                    <span className="text-xs text-slate-500">
                      (due {t.dueDate ?? "—"}, {t.priority})
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <section className="mt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Next up (priority order)
          </h3>
          {week.next.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">No open tasks.</p>
          ) : (
            <ol className="mt-2 list-decimal space-y-1 pl-5" data-testid="week-next">
              {week.next.map((t) => (
                <li key={t.id} className="text-sm text-slate-700 dark:text-slate-300">
                  {t.title}{" "}
                  <span className="text-xs text-slate-500">
                    ({t.priority}
                    {t.dueDate ? `, due ${t.dueDate}` : ""})
                  </span>
                </li>
              ))}
            </ol>
          )}
        </section>

        <section className="mt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Time logged this week
          </h3>
          {week.timeLogged.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">No time logged yet.</p>
          ) : (
            <ul className="mt-2 flex flex-wrap gap-2" data-testid="week-time">
              {week.timeLogged.map((t) => (
                <li
                  key={t.uid}
                  className="rounded-lg bg-slate-50 px-3 py-1.5 text-sm dark:bg-slate-800/60"
                >
                  <span className="font-medium">{t.name}</span>{" "}
                  <span className="text-slate-500">{t.hours}h</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </article>
    </div>
  );
}

/* ------------------------------------------------------------------ page */

type ReportsTab = "daily" | "monthly" | "weekly";

const REPORT_TABS: { key: ReportsTab; label: string; icon: typeof Users }[] = [
  { key: "daily", label: "Daily review", icon: MessageSquare },
  { key: "monthly", label: "Client report", icon: FileText },
  { key: "weekly", label: "Weekly summary", icon: ClipboardList }
];

export function AdminReportsPage() {
  const [tab, setTab] = useState<ReportsTab>("daily");

  return (
    <DashboardShell workspaceLabel="Reports">
      <AdminNav />
      <div className="mx-auto w-full max-w-4xl space-y-5 px-4 pb-16 sm:px-6">
        <div>
          <h1 className="text-xl font-semibold text-slate-800 dark:text-slate-100">Reports</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Daily write-ups, auto-generated client reports and the weekly team summary — all
            printable to PDF.
          </p>
        </div>

        <div
          className="flex gap-1 overflow-x-auto border-b border-slate-200 pb-px dark:border-slate-800 print:hidden"
          role="tablist"
          aria-label="Report sections"
        >
          {REPORT_TABS.map(({ key, label, icon: Icon }) => (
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

        {tab === "daily" && <DailyReview />}
        {tab === "monthly" && <MonthlyReportTab />}
        {tab === "weekly" && <WeeklySummaryTab />}
      </div>
    </DashboardShell>
  );
}

export default AdminReportsPage;
