import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock, Pencil, Plus } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EmployeePage } from "@/features/employee/EmployeeTabBar";
import { api, ApiError } from "@/lib/api";
import type { DailyReport, Paged, TimeEntry } from "@/lib/types";

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

/* ------------------------------------------------------------- daily report */

function ReportCard({ report, onEdit }: { report: DailyReport | null; onEdit: () => void }) {
  if (report) {
    return (
      <Card className="p-5" data-testid="report-view">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="font-semibold text-slate-900 dark:text-white">
              Report — {report.date}
            </h2>
            <Badge variant={report.status === "reviewed" ? "success" : "warning"}>
              {report.status === "reviewed" ? "Reviewed" : "Awaiting review"}
            </Badge>
          </div>
          <Button size="sm" variant="secondary" onClick={onEdit} data-testid="report-edit">
            <Pencil className="h-3.5 w-3.5" aria-hidden /> Edit
          </Button>
        </div>
        <p
          className="mt-3 whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-200"
          data-testid="report-content"
        >
          {report.content}
        </p>
        {report.reviewComment && (
          <div
            className="mt-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
            data-testid="report-review"
          >
            <p className="font-semibold">Owner review</p>
            <p className="mt-1 whitespace-pre-wrap">{report.reviewComment}</p>
          </div>
        )}
      </Card>
    );
  }
  return null;
}

function ReportForm({
  existing,
  onDone,
  onCancel
}: {
  existing: DailyReport | null;
  onDone: () => void;
  onCancel?: () => void;
}) {
  const [date, setDate] = useState(existing?.date ?? today());
  const [content, setContent] = useState(existing?.content ?? "");
  const [error, setError] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: () =>
      existing
        ? api<DailyReport>(`/daily-reports/${existing.id}`, {
            method: "PATCH",
            body: { date, content }
          })
        : api<DailyReport>("/daily-reports", {
            method: "POST",
            body: { date, content }
          }),
    onSuccess: () => {
      setError(null);
      onDone();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  return (
    <Card className="p-5" data-testid="report-form">
      <CardTitle>{existing ? "Edit your report" : "Daily report"}</CardTitle>
      <CardDescription className="mt-1">
        What did you ship today? Your owner reviews it with a comment.
      </CardDescription>
      <form
        className="mt-4 space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (!content.trim()) {
            setError("Write something before saving.");
            return;
          }
          save.mutate();
        }}
      >
        <div className="grid gap-3 sm:grid-cols-[160px_1fr]">
          <div>
            <Label htmlFor="report-date">Date</Label>
            <Input
              id="report-date"
              type="date"
              data-testid="report-date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              required
            />
          </div>
          <div className="sm:col-span-1" />
        </div>
        <div>
          <Label htmlFor="report-content">What you did</Label>
          <textarea
            id="report-content"
            data-testid="report-content-input"
            className="mt-1 min-h-[140px] w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Shipped the Kanban drag-and-drop, fixed two bugs…"
            maxLength={8000}
            required
          />
        </div>
        {error && <Alert variant="error">{error}</Alert>}
        <div className="flex gap-2">
          <Button type="submit" disabled={save.isPending} data-testid="report-submit">
            {save.isPending ? "Saving…" : existing ? "Save changes" : "Submit report"}
          </Button>
          {onCancel && (
            <Button type="button" variant="ghost" onClick={onCancel}>
              Cancel
            </Button>
          )}
        </div>
      </form>
    </Card>
  );
}

/* -------------------------------------------------------------- time entries */

function TimeLog({ onChanged }: { onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const [date, setDate] = useState(today());
  const [hours, setHours] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  const entries = useQuery({
    queryKey: ["time-entries", "mine"],
    queryFn: () => api<Paged<TimeEntry>>("/time-entries?limit=30")
  });
  const summary = useQuery({
    queryKey: ["time-entries", "summary"],
    queryFn: () => api<{ totalHours: number }>("/time-entries/summary")
  });

  const add = useMutation({
    mutationFn: () =>
      api<TimeEntry>("/time-entries", {
        method: "POST",
        body: { date, hours: Number(hours), note }
      }),
    onSuccess: () => {
      setHours("");
      setNote("");
      setError(null);
      setOpen(false);
      void entries.refetch();
      void summary.refetch();
      onChanged();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  const remove = useMutation({
    mutationFn: (id: string) => api(`/time-entries/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      void entries.refetch();
      void summary.refetch();
      onChanged();
    }
  });

  return (
    <Card className="p-5" data-testid="time-log">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 font-semibold text-slate-900 dark:text-white">
            <Clock className="h-4 w-4" aria-hidden /> Time log
          </h2>
          <p className="mt-0.5 text-sm text-slate-500">
            {summary.data ? `${summary.data.totalHours}h logged (all time)` : "—"}
          </p>
        </div>
        <Button size="sm" onClick={() => setOpen((v) => !v)} data-testid="toggle-time-form">
          {open ? "Close" : <><Plus className="h-3.5 w-3.5" aria-hidden /> Log time</>}
        </Button>
      </div>

      {open && (
        <form
          className="mt-4 grid gap-3 sm:grid-cols-[140px_120px_1fr_auto]"
          data-testid="time-form"
          onSubmit={(e) => {
            e.preventDefault();
            const value = Number(hours);
            if (!value || value <= 0 || value > 24) {
              setError("Hours must be between 0 and 24.");
              return;
            }
            add.mutate();
          }}
        >
          <div>
            <Label htmlFor="t-date">Date</Label>
            <Input
              id="t-date"
              type="date"
              data-testid="time-date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              required
            />
          </div>
          <div>
            <Label htmlFor="t-hours">Hours</Label>
            <Input
              id="t-hours"
              type="number"
              min="0.25"
              max="24"
              step="0.25"
              data-testid="time-hours"
              value={hours}
              onChange={(e) => setHours(e.target.value)}
              placeholder="2.5"
              required
            />
          </div>
          <div>
            <Label htmlFor="t-note">Note</Label>
            <Input
              id="t-note"
              data-testid="time-note"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="What was it for?"
              maxLength={500}
            />
          </div>
          <div className="flex items-end">
            <Button type="submit" disabled={add.isPending} data-testid="time-submit">
              {add.isPending ? "Saving…" : "Save"}
            </Button>
          </div>
          {error && (
            <div className="sm:col-span-4">
              <Alert variant="error">{error}</Alert>
            </div>
          )}
        </form>
      )}

      <ul className="mt-4 divide-y divide-slate-100 dark:divide-slate-800" data-testid="time-list">
        {(entries.data?.items ?? []).map((e) => (
          <li key={e.id} className="flex items-center justify-between gap-3 py-2">
            <div className="min-w-0">
              <p className="text-sm font-medium text-slate-700 dark:text-slate-200">
                {e.date} · {e.hours}h
              </p>
              {e.note && (
                <p className="truncate text-xs text-slate-500">{e.note}</p>
              )}
            </div>
            <button
              type="button"
              onClick={() => remove.mutate(e.id)}
              aria-label={`Delete entry ${e.date}`}
              className="rounded p-2 text-slate-400 hover:text-red-600"
            >
              ×
            </button>
          </li>
        ))}
        {entries.data?.items?.length === 0 && (
          <li className="py-3 text-sm text-slate-500">No time logged yet.</li>
        )}
      </ul>
    </Card>
  );
}

/* -------------------------------------------------------------------- page */

export function EmployeeReportsPage() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);

  const reportQuery = useQuery({
    queryKey: ["daily-reports", "mine", today()],
    queryFn: async () => {
      const page = await api<Paged<DailyReport>>(
        `/daily-reports?date=${today()}&limit=5`
      );
      // also fetch yesterday's in case the shift crossed midnight
      const yesterday = new Date(Date.now() - 86_400_000).toISOString().slice(0, 10);
      const prev = await api<Paged<DailyReport>>(
        `/daily-reports?date=${yesterday}&limit=5`
      );
      return [...page.items, ...prev.items].sort((a, b) => b.date.localeCompare(a.date));
    }
  });

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["daily-reports"] });
    void qc.invalidateQueries({ queryKey: ["time-entries"] });
  };

  const reports = reportQuery.data ?? [];
  const current = reports[0] ?? null;
  const showForm = editing || !current;

  return (
    <EmployeePage>
      <div className="mx-auto w-full max-w-2xl space-y-5 px-4 pb-24 sm:px-0">
        <div>
          <h1 className="text-xl font-semibold text-slate-800 dark:text-slate-100">
            Daily report & time
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Your end-of-day write-up and hours — visible to your owner for review.
          </p>
        </div>

        {showForm ? (
          <ReportForm
            existing={editing ? current : null}
            onDone={() => {
              setEditing(false);
              invalidate();
            }}
            onCancel={current ? () => setEditing(false) : undefined}
          />
        ) : (
          current && (
            <ReportCard report={current} onEdit={() => setEditing(true)} />
          )
        )}

        <TimeLog onChanged={invalidate} />

        {reports.length > 1 && (
          <Card className="p-5">
            <CardTitle className="text-sm">Earlier reports</CardTitle>
            <ul className="mt-3 space-y-3" data-testid="earlier-reports">
              {reports.slice(1).map((r) => (
                <li key={r.id} className="rounded-lg border border-slate-100 p-3 dark:border-slate-800">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium">{r.date}</span>
                    <Badge variant={r.status === "reviewed" ? "success" : "warning"}>
                      {r.status === "reviewed" ? "Reviewed" : "Awaiting"}
                    </Badge>
                  </div>
                  <p className="mt-1 line-clamp-3 whitespace-pre-wrap text-sm text-slate-600 dark:text-slate-300">
                    {r.content}
                  </p>
                  {r.reviewComment && (
                    <p className="mt-2 text-xs text-emerald-700 dark:text-emerald-300">
                      <CheckCircle2 className="mr-1 inline h-3 w-3" aria-hidden />
                      {r.reviewComment}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </EmployeePage>
  );
}

export default EmployeeReportsPage;
