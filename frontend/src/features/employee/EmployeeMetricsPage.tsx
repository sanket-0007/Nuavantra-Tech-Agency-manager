import { useAuth } from "@/hooks/useAuth";
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EmployeePage } from "@/features/employee/EmployeeTabBar";
import { api, ApiError } from "@/lib/api";
import type { Client, CsvImportResult, CsvPreviewResult, MetricRow, Paged } from "@/lib/types";

const PLATFORMS = [
  "meta_ads", "google_ads", "ga4", "search_console", "pagespeed",
  "instagram", "facebook", "linkedin", "tiktok", "youtube", "other"
] as const;

const COUNTER_KEYS = [
  "impressions", "clicks", "spend", "conversions", "leads", "revenue", "sessions"
] as const;

function fmt(value: number | null | undefined): string {
  if (value == null) return "—";
  return String(Math.round(value * 100) / 100);
}

/* ------------------------------------------------------------- manual entry */

function ManualEntry({
  clientId,
  onSaved
}: {
  clientId: string;
  onSaved: () => void;
}) {
  const [platform, setPlatform] = useState<string>("meta_ads");
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [counters, setCounters] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: () =>
      api("/metrics", {
        method: "POST",
        body: {
          clientId,
          platform,
          date,
          counters: Object.fromEntries(
            COUNTER_KEYS.map((k) => [k, Number(counters[k]) || 0])
          )
        }
      }),
    onSuccess: () => {
      setCounters({});
      setError(null);
      onSaved();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  return (
    <Card className="p-5" data-testid="employee-metric-form">
      <CardTitle className="text-base">Log metrics</CardTitle>
      <CardDescription className="mt-1">
        One day, one platform — your owner sees it in the dashboard.
      </CardDescription>
      <form
        className="mt-4 space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <div className="grid grid-cols-2 gap-3">
          <div className="col-span-2 sm:col-span-1">
            <Label htmlFor="em-platform">Platform</Label>
            <select
              id="em-platform"
              data-testid="em-platform"
              className="mt-1 h-12 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-600 dark:bg-slate-900"
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
            >
              {PLATFORMS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
          <div className="col-span-2 sm:col-span-1">
            <Label htmlFor="em-date">Date</Label>
            <Input
              id="em-date"
              type="date"
              data-testid="em-date"
              className="h-12"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              required
            />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          {COUNTER_KEYS.map((key) => (
            <div key={key}>
              <Label htmlFor={`em-${key}`}>{key}</Label>
              <Input
                id={`em-${key}`}
                data-testid={`em-${key}`}
                type="number"
                inputMode="decimal"
                min="0"
                step="any"
                className="h-12"
                value={counters[key] ?? ""}
                onChange={(e) => setCounters({ ...counters, [key]: e.target.value })}
                placeholder="0"
              />
            </div>
          ))}
        </div>
        {error && <Alert variant="error">{error}</Alert>}
        <Button
          type="submit"
          disabled={save.isPending}
          className="w-full sm:w-auto"
          data-testid="em-submit"
        >
          {save.isPending ? "Saving…" : "Save metrics"}
        </Button>
      </form>
    </Card>
  );
}

/* --------------------------------------------------------------- CSV import */

function MobileCsvImport({ clientId, onImported }: { clientId: string; onImported: () => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<CsvPreviewResult | null>(null);
  const [csvText, setCsvText] = useState<string | null>(null);
  const [result, setResult] = useState<CsvImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const previewMutation = useMutation({
    mutationFn: (csv: string) =>
      api<CsvPreviewResult>("/metrics/import", {
        method: "POST",
        body: { csv, dryRun: true, clientId }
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
        body: { csv, dryRun: false, clientId }
      }),
    onSuccess: (data) => {
      setResult(data);
      setPreview(null);
      setCsvText(null);
      if (fileRef.current) fileRef.current.value = "";
      setError(null);
      onImported();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  const undoMutation = useMutation({
    mutationFn: (batchId: string) =>
      api<{ deleted: number }>(`/metrics/import/${batchId}/undo`, { method: "POST" }),
    onSuccess: () => {
      setResult(null);
      onImported();
    },
    onError: (e: ApiError) => setError(e.message)
  });

  const onFile = async (file: File) => {
    setPreview(null);
    setResult(null);
    setError(null);
    if (file.size > 2_000_000) {
      setError(`File too large (${file.size.toLocaleString()} bytes) — limit is 2,000,000.`);
      return;
    }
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
    <Card className="p-5" data-testid="employee-csv-import">
      <CardTitle className="text-base">Import CSV</CardTitle>
      <CardDescription className="mt-1">
        Rows default to {clientId ? "this client" : "the selected client"} — preview first,
        then commit. Duplicates are skipped; you can undo.
      </CardDescription>
      <input
        ref={fileRef}
        type="file"
        accept=".csv,text/csv"
        data-testid="em-csv-file"
        className="mt-4 block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-brand-600 file:px-4 file:py-3 file:text-sm file:font-semibold file:text-white"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) void onFile(file);
        }}
      />

      {preview && (
        <div className="mt-4 space-y-3" data-testid="em-csv-preview">
          <div className="flex items-center gap-2">
            <Badge variant={preview.valid ? "success" : "danger"}>
              {preview.valid ? "Ready" : "Needs fixes"}
            </Badge>
            <span className="text-sm text-slate-500">
              {preview.rowCount} row(s), {preview.errorCount} error(s)
            </span>
          </div>
          {preview.errors.length > 0 && (
            <Alert variant="error">
              <ul className="list-inside list-disc">
                {preview.errors.slice(0, 6).map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            </Alert>
          )}
          <div className="flex gap-2">
            <Button
              disabled={!preview.valid || commitMutation.isPending}
              onClick={() => csvText && commitMutation.mutate(csvText)}
              data-testid="em-csv-commit"
            >
              <Upload size={16} />
              {commitMutation.isPending ? "Importing…" : `Import ${preview.rowCount}`}
            </Button>
            <Button variant="ghost" onClick={() => setPreview(null)}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      {result?.batchId && (
        <Alert variant="success" data-testid="em-csv-result">
          Imported {result.imported} row(s)
          {result.skippedDuplicates ? `, skipped ${result.skippedDuplicates} dupes` : ""}.{" "}
          <button
            type="button"
            className="font-semibold underline"
            disabled={undoMutation.isPending}
            onClick={() => undoMutation.mutate(result.batchId!)}
            data-testid="em-csv-undo"
          >
            Undo
          </button>
        </Alert>
      )}
      {error && <div className="mt-3"><Alert variant="error">{error}</Alert></div>}
    </Card>
  );
}

/* --------------------------------------------------------------------- page */

export function EmployeeMetricsPage() {
  const { me } = useAuth();
  const canViewSpend = me?.permissions?.includes("adSpend:read") ?? false;
  const qc = useQueryClient();
  const [clientId, setClientId] = useState("");

  const clientsQuery = useQuery({
    queryKey: ["clients", "all"],
    queryFn: () => api<Paged<Client>>("/clients?limit=100")
  });
  const rowsQuery = useQuery({
    queryKey: ["metrics", "employee", clientId],
    queryFn: () =>
      api<Paged<MetricRow>>(
        `/metrics?limit=50${clientId ? `&clientId=${clientId}` : ""}`
      ),
    enabled: Boolean(clientId),
    placeholderData: (prev) => prev
  });

  const invalidate = () => void qc.invalidateQueries({ queryKey: ["metrics"] });
  const clients = clientsQuery.data?.items ?? [];

  return (
    <EmployeePage>
      <div className="mx-auto w-full max-w-2xl space-y-5 px-4 pb-24 sm:px-0">
        <div>
          <h1 className="text-xl font-semibold text-slate-800 dark:text-slate-100">
            Metrics
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Log ad, web, SEO and social numbers from your phone.
          </p>
        </div>

        <Card className="p-4">
          <Label htmlFor="em-client">Client</Label>
          <select
            id="em-client"
            data-testid="em-client"
            className="mt-1 h-12 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-600 dark:bg-slate-900"
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            required
          >
            <option value="">Select client…</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          {!clientId && (
            <p className="mt-2 text-xs text-slate-500">
              Pick a client to log or import metrics.
            </p>
          )}
        </Card>

        {clientId && (
          <>
            <ManualEntry clientId={clientId} onSaved={invalidate} />
            <MobileCsvImport clientId={clientId} onImported={invalidate} />

            <Card className="p-4 overflow-x-auto" data-testid="em-rows">
              <CardTitle className="text-sm">Recent rows</CardTitle>
              {rowsQuery.isPending && !rowsQuery.data ? (
                <p className="mt-3 text-sm text-slate-500">Loading…</p>
              ) : (rowsQuery.data?.items.length ?? 0) === 0 ? (
                <p className="mt-3 text-sm text-slate-500">No rows yet.</p>
              ) : (
                <table className="mt-3 w-full min-w-[520px] text-sm">
                  <thead>
                    <tr className="text-left text-slate-500">
                      <th className="py-1 pr-3 font-medium">Date</th>
                      <th className="py-1 pr-3 font-medium">Platform</th>
                      <th className="py-1 pr-3 font-medium">Clicks</th>
                      {canViewSpend && (
                        <th className="py-1 pr-3 font-medium">Spend</th>
                      )}
                      <th className="py-1 font-medium">CTR</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(rowsQuery.data?.items ?? []).map((r) => (
                      <tr
                        key={r.id}
                        className="border-t border-slate-100 dark:border-slate-800"
                        data-testid="em-row"
                      >
                        <td className="py-1.5 pr-3">{r.date}</td>
                        <td className="py-1.5 pr-3">
                          <Badge variant="neutral">{r.platform}</Badge>
                        </td>
                        <td className="py-1.5 pr-3">{fmt(r.counters.clicks)}</td>
                        {canViewSpend && (
                          <td className="py-1.5 pr-3">{fmt(r.counters.spend)}</td>
                        )}
                        <td className="py-1.5">{fmt(r.ratios.ctr)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>
          </>
        )}
      </div>
    </EmployeePage>
  );
}

export default EmployeeMetricsPage;
