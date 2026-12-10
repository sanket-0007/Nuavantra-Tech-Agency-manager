import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Link2, Pencil, Plus, RotateCcw, Search, Trash2, X } from "lucide-react";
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
import type { Client, ClientStatus, LiveLink, Paged } from "@/lib/types";
import { ROUTES } from "@/lib/routes";

const STATUS_OPTIONS: { value: ClientStatus; label: string }[] = [
  { value: "prospect", label: "Prospect" },
  { value: "active", label: "Active" },
  { value: "on_hold", label: "On hold" },
  { value: "churned", label: "Churned" }
];

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "neutral" | "danger"> = {
  prospect: "neutral",
  active: "success",
  on_hold: "warning",
  churned: "danger"
};

interface ClientFormState {
  name: string;
  status: ClientStatus;
  notes: string;
  logoUrl: string;
  colors: string;
  fonts: string;
  guidelines: string;
}

const EMPTY_FORM: ClientFormState = {
  name: "",
  status: "prospect",
  notes: "",
  logoUrl: "",
  colors: "",
  fonts: "",
  guidelines: ""
};

function toForm(c: Client): ClientFormState {
  return {
    name: c.name,
    status: c.status,
    notes: c.notes || "",
    logoUrl: c.brandKit?.logoUrl || "",
    colors: (c.brandKit?.colors || []).join(", "),
    fonts: (c.brandKit?.fonts || []).join(", "),
    guidelines: c.brandKit?.guidelines || ""
  };
}

function parseForm(f: ClientFormState) {
  const colors = f.colors
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
  const fonts = f.fonts
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
  return {
    name: f.name.trim(),
    status: f.status,
    notes: f.notes,
    brandKit: {
      logoUrl: f.logoUrl.trim() || null,
      colors,
      fonts,
      guidelines: f.guidelines
    }
  };
}

function ClientForm({
  initial,
  onSubmit,
  onCancel,
  pending,
  error
}: {
  initial: ClientFormState;
  onSubmit: (state: ClientFormState) => void;
  onCancel: () => void;
  pending: boolean;
  error?: string | null;
}) {
  const [state, setState] = useState(initial);
  const set = <K extends keyof ClientFormState>(k: K, v: ClientFormState[K]) =>
    setState((s) => ({ ...s, [k]: v }));

  return (
    <Card className="mb-6">
      <div className="flex items-center justify-between">
        <CardTitle>{initial.name ? "Edit client" : "New client"}</CardTitle>
        <button
          onClick={onCancel}
          aria-label="Close form"
          className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      {error && (
        <Alert variant="error" className="mt-4">
          {error}
        </Alert>
      )}
      <form
        className="mt-4 grid gap-4 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (state.name.trim()) onSubmit(state);
        }}
      >
        <div className="sm:col-span-2">
          <Label htmlFor="client-name">Client name *</Label>
          <Input
            id="client-name"
            required
            maxLength={160}
            placeholder="Acme Co"
            className="mt-1"
            value={state.name}
            onChange={(e) => set("name", e.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="client-status">Status</Label>
          <select
            id="client-status"
            className="mt-1 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
            value={state.status}
            onChange={(e) => set("status", e.target.value as ClientStatus)}
          >
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label htmlFor="client-logo">Logo URL</Label>
          <Input
            id="client-logo"
            type="url"
            placeholder="https://cdn.example.com/logo.png"
            className="mt-1"
            value={state.logoUrl}
            onChange={(e) => set("logoUrl", e.target.value)}
          />
        </div>
        <div className="sm:col-span-2">
          <Label htmlFor="client-notes">Notes</Label>
          <textarea
            id="client-notes"
            maxLength={4000}
            rows={2}
            placeholder="Context, contacts, preferences…"
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            value={state.notes}
            onChange={(e) => set("notes", e.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="client-colors">Brand colours (hex, comma-separated)</Label>
          <Input
            id="client-colors"
            placeholder="#112233, #abcdef"
            className="mt-1"
            value={state.colors}
            onChange={(e) => set("colors", e.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="client-fonts">Brand fonts (comma-separated)</Label>
          <Input
            id="client-fonts"
            placeholder="Inter, Playfair Display"
            className="mt-1"
            value={state.fonts}
            onChange={(e) => set("fonts", e.target.value)}
          />
        </div>
        <div className="sm:col-span-2">
          <Label htmlFor="client-guidelines">Brand guidelines</Label>
          <textarea
            id="client-guidelines"
            rows={2}
            maxLength={4000}
            placeholder="Tone, do/don'ts, logo usage…"
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            value={state.guidelines}
            onChange={(e) => set("guidelines", e.target.value)}
          />
        </div>
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit" disabled={pending}>
            {pending ? "Saving…" : initial.name ? "Save changes" : "Create client"}
          </Button>
          <Button type="button" variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  );
}


const LINK_KINDS = [
  "meta_ads", "google_ads", "ga4", "search_console", "pagespeed",
  "instagram", "facebook", "linkedin", "tiktok", "youtube",
  "drive", "canva", "figma", "other"
] as const;

/**
 * Live Links per client (brief §17.3): every outbound link is https-only
 * (enforced server-side) and opens in a new tab with rel="noopener noreferrer".
 */
function LiveLinksPanel({
  client,
  canWrite,
  onClose,
  onChanged
}: {
  client: Client;
  canWrite: boolean;
  onClose: () => void;
  onChanged: () => void;
}) {
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  const [kind, setKind] = useState<string>("meta_ads");
  const [error, setError] = useState<string | null>(null);
  const links = client.liveLinks ?? [];

  const add = useMutation({
    mutationFn: () =>
      api<LiveLink>(`/clients/${client.id}/links`, {
        method: "POST",
        body: { label: label.trim(), url: url.trim(), kind }
      }),
    onSuccess: () => {
      setLabel("");
      setUrl("");
      setError(null);
      onChanged();
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not add link.")
  });

  const remove = useMutation({
    mutationFn: (linkId: string) =>
      api(`/clients/${client.id}/links/${linkId}`, { method: "DELETE" }),
    onSuccess: () => onChanged(),
    onError: (e) => setError(e instanceof Error ? e.message : "Could not remove link.")
  });

  return (
    <Card className="mb-6 p-5" data-testid="live-links-panel">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 font-semibold text-slate-900 dark:text-white">
            <Link2 className="h-4 w-4" aria-hidden /> Live links — {client.name}
          </h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Jump straight to Meta Ads, GA4, Search Console, PageSpeed, Drive, Canva…
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close live links"
          className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      </div>

      {links.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500" data-testid="no-live-links">
          No live links yet{canWrite ? " — add the first one below." : "."}
        </p>
      ) : (
        <ul className="mt-4 flex flex-wrap gap-2" data-testid="live-links-list">
          {links.map((link) => (
            <li key={link.id} className="flex items-center gap-1">
              <a
                href={link.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:border-brand-400 hover:text-brand-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                data-testid={`live-link-${link.kind}`}
                title={link.url}
              >
                <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                {link.label}
                <span className="text-xs text-slate-400">Open Live Data</span>
              </a>
              {canWrite && (
                <button
                  type="button"
                  onClick={() => remove.mutate(link.id)}
                  disabled={remove.isPending}
                  aria-label={`Remove link ${link.label}`}
                  className="rounded-lg p-2 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {canWrite && (
        <form
          className="mt-4 grid gap-3 sm:grid-cols-[1fr_1.4fr_auto_auto]"
          onSubmit={(e) => {
            e.preventDefault();
            if (!label.trim() || !url.trim()) {
              setError("Label and URL are required.");
              return;
            }
            add.mutate();
          }}
        >
          <div>
            <Label htmlFor={`ll-label-${client.id}`}>Label</Label>
            <Input
              id={`ll-label-${client.id}`}
              data-testid="live-link-label"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="Meta Ads Manager"
              maxLength={80}
              required
            />
          </div>
          <div>
            <Label htmlFor={`ll-url-${client.id}`}>URL (https only)</Label>
            <Input
              id={`ll-url-${client.id}`}
              data-testid="live-link-url"
              type="url"
              inputMode="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://ads.facebook.com/manage"
              maxLength={2048}
              required
            />
          </div>
          <div>
            <Label htmlFor={`ll-kind-${client.id}`}>Kind</Label>
            <select
              id={`ll-kind-${client.id}`}
              data-testid="live-link-kind"
              className="mt-1 h-11 rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
              value={kind}
              onChange={(e) => setKind(e.target.value)}
            >
              {LINK_KINDS.map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <Button type="submit" disabled={add.isPending} data-testid="live-link-add">
              {add.isPending ? "Adding…" : "Add link"}
            </Button>
          </div>
          {error && (
            <div className="sm:col-span-4">
              <Alert variant="error">{error}</Alert>
            </div>
          )}
        </form>
      )}
    </Card>
  );
}

export default function ClientsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [showDeleted, setShowDeleted] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Client | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [linksClient, setLinksClient] = useState<Client | null>(null);

  // server does prefix search on q; debounce is handled by react-query keying
  const query = useQuery({
    queryKey: ["clients", search, statusFilter],
    queryFn: () => {
      const params = new URLSearchParams({ limit: "50" });
      if (search.trim()) params.set("q", search.trim());
      if (statusFilter) params.set("status", statusFilter);
      return api<Paged<Client>>(`/clients?${params.toString()}`);
    }
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["clients"] });
    // refresh the open Live Links panel with the saved copy
    setLinksClient((prev) => {
      if (!prev) return prev;
      const fresh = queryClient
        .getQueryData<Paged<Client>>(["clients", search, statusFilter])
        ?.items.find((c) => c.id === prev.id);
      return fresh ?? prev;
    });
  };

  const save = useMutation({
    mutationFn: (input: { id?: string; state: ClientFormState }) =>
      input.id
        ? api<Client>(`/clients/${input.id}`, { method: "PATCH", body: parseForm(input.state) })
        : api<Client>("/clients", { method: "POST", body: parseForm(input.state) }),
    onSuccess: () => {
      setFormOpen(false);
      setEditing(null);
      setFormError(null);
      void invalidate();
    },
    onError: (e) => setFormError(e instanceof Error ? e.message : "Could not save client.")
  });

  const remove = useMutation({
    mutationFn: (id: string) => api(`/clients/${id}`, { method: "DELETE" }),
    onSuccess: () => void invalidate()
  });

  const restore = useMutation({
    mutationFn: (id: string) => api<Client>(`/clients/${id}/restore`, { method: "POST" }),
    onSuccess: () => void invalidate()
  });

  const visible = useMemo(() => {
    const items = query.data?.items ?? [];
    return showDeleted ? items : items.filter((c) => !c.isDeleted);
  }, [query.data, showDeleted]);

  return (
    <DashboardShell workspaceLabel="Clients">
      <AdminNav />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Clients</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Manage client accounts, status and brand kits.
          </p>
        </div>
        <Button
          onClick={() => {
            setEditing(null);
            setFormError(null);
            setFormOpen(true);
          }}
        >
          <Plus className="h-4 w-4" aria-hidden /> New client
        </Button>
      </div>

      {formOpen && (
        <ClientForm
          initial={editing ? toForm(editing) : EMPTY_FORM}
          pending={save.isPending}
          error={formError}
          onCancel={() => {
            setFormOpen(false);
            setEditing(null);
          }}
          onSubmit={(state) => save.mutate({ id: editing?.id, state })}
        />
      )}

      <Card className="mb-6">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[200px] flex-1">
            <Label htmlFor="client-search">Search</Label>
            <div className="relative mt-1">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden
              />
              <Input
                id="client-search"
                placeholder="Search by name…"
                className="pl-9"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </div>
          <div>
            <Label htmlFor="client-filter">Status</Label>
            <select
              id="client-filter"
              className="mt-1 h-11 rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All statuses</option>
              {STATUS_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
          <label className="flex h-11 cursor-pointer items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
            <input
              type="checkbox"
              checked={showDeleted}
              onChange={(e) => setShowDeleted(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300"
            />
            Show deleted
          </label>
        </div>
      </Card>

      {linksClient && (
        <LiveLinksPanel
          client={
            visible.find((c) => c.id === linksClient.id) ?? linksClient
          }
          canWrite
          onClose={() => setLinksClient(null)}
          onChanged={invalidate}
        />
      )}

      {query.isLoading ? (
        <LoadingBlock label="Loading clients…" />
      ) : query.isError ? (
        <PageError message="Could not load clients." onRetry={() => void query.refetch()} />
      ) : visible.length === 0 ? (
        <Card>
          <CardTitle>No clients yet</CardTitle>
          <CardDescription>
            {search || statusFilter
              ? "Nothing matches your filters — try clearing them."
              : "Add your first client to start tracking work, brand kits and status."}
          </CardDescription>
        </Card>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {visible.map((c) => (
            <li key={c.id}>
              <Card className={c.isDeleted ? "opacity-60" : ""}>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-slate-900 dark:text-white">{c.name}</p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {formatDate(c.createdAt) || "—"}
                      {c.brandKit?.logoUrl ? " · logo ✓" : ""}
                      {(c.brandKit?.colors?.length ?? 0) > 0
                        ? ` · ${c.brandKit!.colors!.length} colour(s)`
                        : ""}
                    </p>
                  </div>
                  <Badge variant={c.isDeleted ? "danger" : STATUS_VARIANT[c.status] || "neutral"}>
                    {c.isDeleted ? "deleted" : c.status}
                  </Badge>
                </div>
                {c.notes && (
                  <p className="mt-2 line-clamp-2 text-sm text-slate-500 dark:text-slate-400">
                    {c.notes}
                  </p>
                )}
                <div className="mt-4 flex gap-2">
                  {c.isDeleted ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => restore.mutate(c.id)}
                      disabled={restore.isPending}
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden /> Restore
                    </Button>
                  ) : (
                    <>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => setLinksClient(c)}
                        data-testid={`live-links-${c.id}`}
                      >
                        <Link2 className="h-3.5 w-3.5" aria-hidden /> Links (
                        {(c.liveLinks ?? []).length})
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setEditing(c);
                          setFormError(null);
                          setFormOpen(true);
                          window.scrollTo({ top: 0, behavior: "smooth" });
                        }}
                      >
                        <Pencil className="h-3.5 w-3.5" aria-hidden /> Edit
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
                        onClick={() => {
                          if (window.confirm(`Delete client "${c.name}"? It can be restored.`))
                            remove.mutate(c.id);
                        }}
                        disabled={remove.isPending}
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden /> Delete
                      </Button>
                    </>
                  )}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}

      <p className="mt-6 text-xs text-slate-400">
        Deleted clients are hidden from lists and can be restored — nothing is permanently removed
        from this screen. Need employees on a client? That arrives with Tasks &amp; Kanban (
        {ROUTES.admin}).
      </p>
    </DashboardShell>
  );
}
