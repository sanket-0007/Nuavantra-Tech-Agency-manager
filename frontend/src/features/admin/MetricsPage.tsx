import { useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { Download, Table2, Upload } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { AdminNav } from "@/components/shell/AdminNav";
import { api, ApiError } from "@/lib/api";
import { ROUTES } from "@/lib/routes";
import type {
  Client,
  CsvImportResult,
  CsvPreviewResult,
  MetricAggregate,
  MetricRow,
  Paged
} from "@/lib/types";

const PLATFORMS = [
  "meta_ads",
  "google_ads",
  "ga4",
  "search_console",
  "pagespeed",
  "instagram",
  "facebook",
  "linkedin",
  "tiktok",
  "youtube",
  "other"
] as const;

const COUNTER_KEYS = [
  "impressions",
  "clicks",
  "spend",
  "conversions",
  "leads",
  "revenue",
  "sessions"
] as const;

function fmtNum(value: number | null | undefined): string {
  if (value == null) return "—";
  if (Math.abs(value) >= 1000) return value.toLocaleString(undefined, { maximumFractionDigits: 0 });
  return String(Math.round(value * 100) / 100);
}

/* ------------------------------------------------------------------ charts */

function TrendChart({ trend }: { trend: MetricAggregate["trend"] }) {
  if (trend.length === 0) return null;
  return (
    <Card className="p-4" data-testid="trend-chart">
      <CardTitle className="text-sm">Trend</CardTitle>
      <div className="mt-3 h-56" data-testid="trend-chart-canvas">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={trend}>
            <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.3} />
            <XAxis dataKey="period" tick={{ fontSize: 11 }} />
            <YAxis tick={{ fontSize: 11 }} width={44} />
            <Tooltip />
            <Legend />
            <Line type="monotone" dataKey="clicks" stroke="#2563eb" strokeWidth={2} dot={false} />
            <Line type="monotone" dataKey="impressions" stroke="#7c3aed" strokeWidth={2} dot={false} />
            <Line type="monotone" dataKey="spend" stroke="#db2777" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

function PlatformChart({ byPlatform }: { byPlatform: MetricAggregate["byPlatform"] }) {
  if (byPlatform.length === 0) return null;
  return (
    <Card className="p-4" data-testid="platform-chart">
      <CardTitle className="text-sm">Platform comparison (spend vs revenue)</CardTitle>
      <div className="mt-3 h-56" data-testid="platform-chart-canvas">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={byPlatform}>
            <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.3} />
            <XAxis dataKey="platform" tick={{ fontSize: 11 }} />
            <YAxis tick={{ fontSize: 11 }} width={44} />
            <Tooltip />
            <Legend />
            <Bar dataKey="spend" fill="#db2777" radius={[4, 4, 0, 0]} />
            <Bar dataKey="revenue" fill="#059669" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

function MoMTable({
  monthOverMonth
}: {
  monthOverMonth: MetricAggregate["monthOverMonth"];
}) {
  if (monthOverMonth.length === 0) return null;
  return (
    <Card className="p-4 overflow-x-auto" data-testid="mom-table">
      <CardTitle className="text-sm">Month over month</CardTitle>
      <table className="mt-3 w-full min-w-[520px] text-sm">
        <thead>
          <tr className="text-left text-slate-500 dark:text-slate-400">
            <th className="py-1 pr-3 font-medium">Month</th>
            <th className="py-1 pr-3 font-medium">Clicks</th>
            <th className="py-1 pr-3 font-medium">Spend</th>
            <th className="py-1 pr-3 font-medium">Revenue</th>
            <th className="py-1 font-medium">vs prev</th>
          </tr>
        </thead>
        <tbody>
          {monthOverMonth.map((m) => (
            <tr key={m.month} className="border-t border-slate-100 dark:border-slate-800">
              <td className="py-1.5 pr-3 font-medium text-slate-700 dark:text-slate-200">
                {m.month}
              </td>
              <td className="py-1.5 pr-3">{fmtNum(m.totals.clicks)}</td>
              <td className="py-1.5 pr-3">{fmtNum(m.totals.spend)}</td>
              <td className="py-1.5 pr-3">{fmtNum(m.totals.revenue)}</td>
              <td className="py-1.5">
                {m.momChangePct ? (
                  <Badge
                    variant={
                      (m.momChangePct.clicks ?? 0) >= 0 ? "success" : "danger"
                    }
                  >
                    {(m.momChangePct.clicks ?? 0) >= 0 ? "+" : ""}
                    {m.momChangePct.clicks ?? 0}% clicks
                  </Badge>
                ) : (
                  <span className="text-slate-400">—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

/* ------------------------------------------------------------- import flow */

function CsvImportPanel({ onImported }: { onImported: () => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [csvText, setCsvText] = useState<string | null>(null);
  const [fileName, setFileName] = useState("");
  const [preview, setPreview] = useState<CsvPreviewResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastBatch, setLastBatch] = useState<string | null>(null);
  const [result, setResult] = useState<CsvImportResult | null>(null);

  const previewMutation = useMutation({
    mutationFn: (csv: string) =>
      api<CsvPreviewResult>("/metrics/import", {
        method: "POST",
        body: { csv, dryRun: true }
      }),
    onSuccess: (data) => {
      setPreview(data);
      setError(null);
    },
    onError: (e: ApiError) => setError(e.message)
  });

  const commitMutation = useMutation({
    mutationFn: (csv: string) =>
      api<CsvImportResult>("/metrics/import", {
        method: "POST",
        body: { csv, dryRun: false }
      }),
    onSuccess: (data) => {
      setResult(data);
      setPreview(null);
      setCsvText(null);
      setFileName("");
      if (fileRef.current) fileRef.current.value = "";
      setLastBatch(data.batchId ?? null);
      setError(null);
      onImported();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  const undoMutation = useMutation({
    mutationFn: (batchId: string) =>
      api<{ deleted: number }>(`/metrics/import/${batchId}/undo`, { method: "POST" }),
    onSuccess: () => {
      setLastBatch(null);
      setResult(null);
      onImported();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  const onFile = async (file: File) => {
    setFileName(file.name);
    setPreview(null);
    setResult(null);
    setError(null);
    if (file.size > 2_000_000) {
      setError(`File is too large (${file.size.toLocaleString()} bytes) — limit is 2,000,000.`);
      setCsvText(null);
      return;
    }
    // FileReader (not file.text()) — works in every browser + jsdom alike
    const text = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result ?? ""));
      reader.onerror = () => reject(reader.error ?? new Error("Could not read file."));
      reader.readAsText(file);
    });
    setCsvText(text);
    previewMutation.mutate(text);
  };

  return (
    <Card className="p-6" data-testid="csv-import-panel">
      <CardTitle>CSV import</CardTitle>
      <CardDescription className="mt-1">
        Up to 2 MB / 1,000 rows. Preview validates every row before anything is
        written; duplicates are skipped; each import can be undone as one batch.
      </CardDescription>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <input
          ref={fileRef}
          type="file"
          accept=".csv,text/csv"
          data-testid="csv-file-input"
          className="block w-full max-w-xs text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-brand-600 file:px-4 file:py-2 file:text-sm file:font-semibold file:text-white hover:file:bg-brand-700"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void onFile(file);
          }}
        />
        {fileName && <span className="text-sm text-slate-500">{fileName}</span>}
      </div>

      {previewMutation.isPending && (
        <p className="mt-3 text-sm text-slate-500">Validating…</p>
      )}

      {preview && (
        <div className="mt-4 space-y-3" data-testid="csv-preview">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={preview.valid ? "success" : "danger"}>
              {preview.valid ? "Ready to import" : "Needs fixes"}
            </Badge>
            <span className="text-sm text-slate-500">
              {preview.rowCount} row(s), {preview.errorCount} error(s)
            </span>
          </div>

          <div className="rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
            <p className="font-semibold text-slate-600 dark:text-slate-300">Column mapping</p>
            <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-slate-500 dark:text-slate-400">
              {Object.entries(preview.mapping).map(([field, header]) => (
                <li key={field}>
                  {field} ← {header}
                </li>
              ))}
            </ul>
          </div>

          {preview.errors.length > 0 && (
            <Alert variant="error" data-testid="csv-errors">
              <ul className="list-inside list-disc">
                {preview.errors.slice(0, 8).map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            </Alert>
          )}
          {preview.warnings.length > 0 && (
            <Alert variant="info">
              <ul className="list-inside list-disc">
                {preview.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </Alert>
          )}

          {preview.sample.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[480px] text-xs">
                <thead>
                  <tr className="text-left text-slate-500">
                    <th className="py-1 pr-2">Line</th>
                    <th className="py-1 pr-2">Date</th>
                    <th className="py-1 pr-2">Platform</th>
                    <th className="py-1 pr-2">Client</th>
                    <th className="py-1">Clicks</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.sample.map((row) => (
                    <tr key={String(row.line)} className="border-t border-slate-100 dark:border-slate-800">
                      <td className="py-1 pr-2">{String(row.line)}</td>
                      <td className="py-1 pr-2">{String(row.date)}</td>
                      <td className="py-1 pr-2">{String(row.platform)}</td>
                      <td className="py-1 pr-2">{String(row.clientId)}</td>
                      <td className="py-1">{String(row.clicks ?? "—")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex gap-2">
            <Button
              disabled={!preview.valid || commitMutation.isPending}
              onClick={() => csvText && commitMutation.mutate(csvText)}
              data-testid="csv-commit"
            >
              <Upload size={16} />
              {commitMutation.isPending ? "Importing…" : `Import ${preview.rowCount} rows`}
            </Button>
            <Button variant="ghost" onClick={() => setPreview(null)}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      {result && result.batchId && (
        <Alert variant="success" data-testid="csv-result">
          Imported {result.imported} row(s)
          {result.skippedDuplicates ? `, skipped ${result.skippedDuplicates} duplicate(s)` : ""}.{" "}
          <button
            type="button"
            className="font-semibold underline"
            disabled={undoMutation.isPending}
            onClick={() => undoMutation.mutate(result.batchId!)}
            data-testid="csv-undo"
          >
            {undoMutation.isPending ? "Undoing…" : "Undo this import"}
          </button>
        </Alert>
      )}
      {lastBatch && !result && (
        <Alert variant="info">
          Last import batch: {lastBatch.slice(0, 8)}…{" "}
          <button
            type="button"
            className="font-semibold underline"
            onClick={() => undoMutation.mutate(lastBatch)}
          >
            Undo
          </button>
        </Alert>
      )}
      {error && <div className="mt-3"><Alert variant="error">{error}</Alert></div>}
    </Card>
  );
}

/* ------------------------------------------------------------ manual entry */

function ManualEntry({ clients, onSaved }: { clients: Client[]; onSaved: () => void }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({
    clientId: "",
    platform: "meta_ads",
    date: new Date().toISOString().slice(0, 10),
    impressions: "",
    clicks: "",
    spend: "",
    conversions: "",
    leads: "",
    revenue: "",
    sessions: ""
  });
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: () =>
      api("/metrics", {
        method: "POST",
        body: {
          clientId: form.clientId,
          platform: form.platform,
          date: form.date,
          counters: Object.fromEntries(
            COUNTER_KEYS.map((k) => [k, Number(form[k]) || 0])
          )
        }
      }),
    onSuccess: () => {
      setOpen(false);
      setError(null);
      setForm((f) => ({
        ...f,
        impressions: "", clicks: "", spend: "", conversions: "",
        leads: "", revenue: "", sessions: ""
      }));
      onSaved();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  if (!open) {
    return (
      <Button onClick={() => setOpen(true)} data-testid="toggle-manual-entry">
        + Manual entry
      </Button>
    );
  }

  return (
    <Card className="p-6" data-testid="manual-entry-form">
      <CardTitle>Manual entry</CardTitle>
      <form
        className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!form.clientId) {
            setError("Pick a client.");
            return;
          }
          mutation.mutate();
        }}
      >
        <div>
          <Label htmlFor="m-client">Client</Label>
          <select
            id="m-client"
            data-testid="metric-client"
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
            value={form.clientId}
            onChange={(e) => setForm({ ...form, clientId: e.target.value })}
            required
          >
            <option value="">Select…</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label htmlFor="m-platform">Platform</Label>
          <select
            id="m-platform"
            data-testid="metric-platform"
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
            value={form.platform}
            onChange={(e) => setForm({ ...form, platform: e.target.value })}
          >
            {PLATFORMS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label htmlFor="m-date">Date</Label>
          <Input
            id="m-date"
            type="date"
            data-testid="metric-date"
            value={form.date}
            onChange={(e) => setForm({ ...form, date: e.target.value })}
            required
          />
        </div>
        {COUNTER_KEYS.map((key) => (
          <div key={key}>
            <Label htmlFor={`m-${key}`}>{key}</Label>
            <Input
              id={`m-${key}`}
              data-testid={`metric-${key}`}
              type="number"
              min="0"
              step="any"
              value={form[key]}
              onChange={(e) => setForm({ ...form, [key]: e.target.value })}
              placeholder="0"
            />
          </div>
        ))}
        {error && (
          <div className="sm:col-span-2 lg:col-span-4">
            <Alert variant="error">{error}</Alert>
          </div>
        )}
        <div className="flex gap-2 sm:col-span-2 lg:col-span-4">
          <Button type="submit" disabled={mutation.isPending} data-testid="metric-submit">
            {mutation.isPending ? "Saving…" : "Save row"}
          </Button>
          <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  );
}

/* ------------------------------------------------------------------- page */

export function MetricsPage() {
  const qc = useQueryClient();
  const [clientId, setClientId] = useState("");
  const [platform, setPlatform] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");

  const params = useMemo(() => {
    const p = new URLSearchParams();
    if (clientId) p.set("clientId", clientId);
    if (platform) p.set("platform", platform);
    if (from) p.set("from", from);
    if (to) p.set("to", to);
    p.set("limit", "100");
    return p.toString();
  }, [clientId, platform, from, to]);

  const rowsQuery = useQuery({
    queryKey: ["metrics", "list", params],
    queryFn: () => api<Paged<MetricRow>>(`/metrics?${params}`),
    // keep the previous page visible while a filter change refetches —
    // otherwise the whole screen flashes to a spinner mid-interaction
    placeholderData: (prev) => prev
  });
  const aggQuery = useQuery({
    queryKey: ["metrics", "aggregate", params],
    queryFn: () => api<MetricAggregate>(`/metrics/aggregate?${params}`)
  });
  const clientsQuery = useQuery({
    queryKey: ["clients", "all"],
    queryFn: () => api<Paged<Client>>("/clients?limit=100")
  });

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["metrics"] });
  };

  const exportHref = useMemo(() => {
    const p = new URLSearchParams();
    if (clientId) p.set("clientId", clientId);
    if (platform) p.set("platform", platform);
    if (from) p.set("from", from);
    if (to) p.set("to", to);
    return `/api/v1/metrics/export?${p.toString()}`;
  }, [clientId, platform, from, to]);

  if (rowsQuery.isPending && !rowsQuery.data) return <LoadingBlock />;
  if (rowsQuery.isError) {
    return (
      <PageError
        message={
          rowsQuery.error instanceof ApiError
            ? `Couldn't load metrics: ${rowsQuery.error.message}`
            : "Couldn't load metrics — unknown error."
        }
        onRetry={() => void rowsQuery.refetch()}
      />
    );
  }

  const rows = rowsQuery.data?.items ?? [];

  return (
    <DashboardShell workspaceLabel="Metrics">
      <AdminNav />
      <div className="mx-auto w-full max-w-6xl space-y-5 px-4 pb-16 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold text-slate-800 dark:text-slate-100">
              Performance metrics
            </h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Ad, web, SEO and social numbers — entered by hand or imported from CSV.
            </p>
          </div>
          <a
            href={exportHref}
            download="metrics.csv"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
            data-testid="export-csv"
          >
            <Download size={16} /> Export CSV
          </a>
        </div>

        {/* filters */}
        <Card className="p-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <Label htmlFor="f-client">Client</Label>
              <select
                id="f-client"
                data-testid="filter-client"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
                value={clientId}
                onChange={(e) => setClientId(e.target.value)}
              >
                <option value="">All clients</option>
                {(clientsQuery.data?.items ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="f-platform">Platform</Label>
              <select
                id="f-platform"
                data-testid="filter-platform"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
                value={platform}
                onChange={(e) => setPlatform(e.target.value)}
              >
                <option value="">All platforms</option>
                {PLATFORMS.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="f-from">From</Label>
              <Input
                id="f-from"
                type="date"
                data-testid="filter-from"
                value={from}
                onChange={(e) => setFrom(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="f-to">To</Label>
              <Input
                id="f-to"
                type="date"
                data-testid="filter-to"
                value={to}
                onChange={(e) => setTo(e.target.value)}
              />
            </div>
          </div>
        </Card>

        <div className="grid gap-5 lg:grid-cols-2">
          <TrendChart trend={aggQuery.data?.trend ?? []} />
          <PlatformChart byPlatform={aggQuery.data?.byPlatform ?? []} />
        </div>
        <MoMTable monthOverMonth={aggQuery.data?.monthOverMonth ?? []} />

        <CsvImportPanel onImported={invalidate} />
        <ManualEntry clients={clientsQuery.data?.items ?? []} onSaved={invalidate} />

        {/* rows table */}
        <Card className="p-4 overflow-x-auto" data-testid="metrics-table">
          <div className="flex items-center justify-between">
            <CardTitle className="text-sm">
              Rows ({rows.length}
              {rowsQuery.data?.nextCursor ? "+" : ""})
            </CardTitle>
            <Table2 size={16} className="text-slate-400" />
          </div>
          {rows.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500">
              No rows yet — add a manual entry or import a CSV.
            </p>
          ) : (
            <table className="mt-3 w-full min-w-[720px] text-sm">
              <thead>
                <tr className="text-left text-slate-500 dark:text-slate-400">
                  <th className="py-1 pr-3 font-medium">Date</th>
                  <th className="py-1 pr-3 font-medium">Platform</th>
                  <th className="py-1 pr-3 font-medium">Client</th>
                  <th className="py-1 pr-3 font-medium">Impr.</th>
                  <th className="py-1 pr-3 font-medium">Clicks</th>
                  <th className="py-1 pr-3 font-medium">Spend</th>
                  <th className="py-1 pr-3 font-medium">CTR</th>
                  <th className="py-1 pr-3 font-medium">CPC</th>
                  <th className="py-1 font-medium">ROAS</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr
                    key={r.id}
                    className="border-t border-slate-100 dark:border-slate-800"
                    data-testid="metric-row"
                  >
                    <td className="py-1.5 pr-3">{r.date}</td>
                    <td className="py-1.5 pr-3">
                      <Badge variant="neutral">{r.platform}</Badge>
                    </td>
                    <td className="py-1.5 pr-3">
                      {clientsQuery.data?.items.find((c) => c.id === r.clientId)?.name ??
                        r.clientId}
                    </td>
                    <td className="py-1.5 pr-3">{fmtNum(r.counters.impressions)}</td>
                    <td className="py-1.5 pr-3">{fmtNum(r.counters.clicks)}</td>
                    <td className="py-1.5 pr-3">{fmtNum(r.counters.spend)}</td>
                    <td className="py-1.5 pr-3">{fmtNum(r.ratios.ctr)}%</td>
                    <td className="py-1.5 pr-3">{fmtNum(r.ratios.cpc)}</td>
                    <td className="py-1.5">{fmtNum(r.ratios.roas)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <p className="text-xs text-slate-400">
          Data stays in this workspace ·{" "}
          <a className="underline" href={ROUTES.adminApprovals}>
            approvals tracker
          </a>
        </p>
      </div>
    </DashboardShell>
  );
}

export default MetricsPage;
