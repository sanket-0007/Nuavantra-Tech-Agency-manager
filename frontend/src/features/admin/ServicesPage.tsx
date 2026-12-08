import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2, X } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { AdminNav } from "@/components/shell/AdminNav";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { Paged, ServiceItem } from "@/lib/types";

interface ServiceFormState {
  name: string;
  description: string;
  rate: string;
  status: "active" | "inactive";
}

const EMPTY: ServiceFormState = { name: "", description: "", rate: "", status: "active" };

function toForm(s: ServiceItem): ServiceFormState {
  return {
    name: s.name,
    description: s.description || "",
    rate: s.defaultRatePerHour != null ? String(s.defaultRatePerHour) : "",
    status: s.status
  };
}

export default function ServicesPage() {
  const queryClient = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<ServiceItem | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [state, setState] = useState<ServiceFormState>(EMPTY);

  const query = useQuery({
    queryKey: ["services"],
    queryFn: () => api<Paged<ServiceItem>>("/services?limit=50")
  });

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["services"] });

  const save = useMutation({
    mutationFn: (input: { id?: string; state: ServiceFormState }) => {
      const body = {
        name: input.state.name.trim(),
        description: input.state.description.trim(),
        defaultRatePerHour: input.state.rate === "" ? null : Number(input.state.rate),
        status: input.state.status
      };
      return input.id
        ? api<ServiceItem>(`/services/${input.id}`, { method: "PATCH", body })
        : api<ServiceItem>("/services", { method: "POST", body });
    },
    onSuccess: () => {
      setFormOpen(false);
      setEditing(null);
      setFormError(null);
      setState(EMPTY);
      void invalidate();
    },
    onError: (e) => setFormError(e instanceof Error ? e.message : "Could not save service.")
  });

  const remove = useMutation({
    mutationFn: (id: string) => api(`/services/${id}`, { method: "DELETE" }),
    onSuccess: () => void invalidate()
  });

  const openNew = () => {
    setEditing(null);
    setState(EMPTY);
    setFormError(null);
    setFormOpen(true);
  };
  const openEdit = (s: ServiceItem) => {
    setEditing(s);
    setState(toForm(s));
    setFormError(null);
    setFormOpen(true);
  };

  const set = <K extends keyof ServiceFormState>(k: K, v: ServiceFormState[K]) =>
    setState((prev) => ({ ...prev, [k]: v }));

  return (
    <DashboardShell workspaceLabel="Services">
      <AdminNav />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Services</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Your catalogue — used on tasks, quotes and reports.
          </p>
        </div>
        <Button onClick={openNew}>
          <Plus className="h-4 w-4" aria-hidden /> New service
        </Button>
      </div>

      {formOpen && (
        <Card className="mb-6">
          <div className="flex items-center justify-between">
            <CardTitle>{editing ? "Edit service" : "New service"}</CardTitle>
            <button
              onClick={() => setFormOpen(false)}
              aria-label="Close form"
              className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          {formError && (
            <Alert variant="error" className="mt-4">
              {formError}
            </Alert>
          )}
          <form
            className="mt-4 grid gap-4 sm:grid-cols-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (state.name.trim()) save.mutate({ id: editing?.id, state });
            }}
          >
            <div>
              <Label htmlFor="svc-name">Service name *</Label>
              <Input
                id="svc-name"
                required
                maxLength={160}
                placeholder="SEO Audit"
                className="mt-1"
                value={state.name}
                onChange={(e) => set("name", e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="svc-rate">Default rate / hour (USD)</Label>
              <Input
                id="svc-rate"
                type="number"
                min="0"
                step="0.01"
                placeholder="120"
                className="mt-1"
                value={state.rate}
                onChange={(e) => set("rate", e.target.value)}
              />
            </div>
            <div className="sm:col-span-2">
              <Label htmlFor="svc-desc">Description</Label>
              <textarea
                id="svc-desc"
                rows={2}
                maxLength={4000}
                placeholder="What does this service include?"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                value={state.description}
                onChange={(e) => set("description", e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="svc-status">Status</Label>
              <select
                id="svc-status"
                className="mt-1 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
                value={state.status}
                onChange={(e) => set("status", e.target.value as "active" | "inactive")}
              >
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
              </select>
            </div>
            <div className="flex gap-2 sm:col-span-2">
              <Button type="submit" disabled={save.isPending}>
                {save.isPending ? "Saving…" : editing ? "Save changes" : "Create service"}
              </Button>
              <Button type="button" variant="secondary" onClick={() => setFormOpen(false)}>
                Cancel
              </Button>
            </div>
          </form>
        </Card>
      )}

      {query.isLoading ? (
        <LoadingBlock label="Loading services…" />
      ) : query.isError ? (
        <PageError message="Could not load services." onRetry={() => void query.refetch()} />
      ) : (query.data?.items.length ?? 0) === 0 ? (
        <Card>
          <CardTitle>No services yet</CardTitle>
          <CardDescription>
            Add what your agency sells — SEO, ads, design — so tasks and reports can reference them.
          </CardDescription>
        </Card>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {query.data!.items.map((s) => (
            <li key={s.id}>
              <Card>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-slate-900 dark:text-white">{s.name}</p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {s.defaultRatePerHour != null ? `$${s.defaultRatePerHour}/hr` : "No rate"} ·{" "}
                      {formatDate(s.createdAt) || "—"}
                    </p>
                  </div>
                  <Badge variant={s.status === "active" ? "success" : "neutral"}>{s.status}</Badge>
                </div>
                {s.description && (
                  <p className="mt-2 line-clamp-3 text-sm text-slate-500 dark:text-slate-400">
                    {s.description}
                  </p>
                )}
                <div className="mt-4 flex gap-2">
                  <Button size="sm" variant="secondary" onClick={() => openEdit(s)}>
                    <Pencil className="h-3.5 w-3.5" aria-hidden /> Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
                    onClick={() => {
                      if (window.confirm(`Remove service "${s.name}"?`)) remove.mutate(s.id);
                    }}
                    disabled={remove.isPending}
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden /> Remove
                  </Button>
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </DashboardShell>
  );
}
