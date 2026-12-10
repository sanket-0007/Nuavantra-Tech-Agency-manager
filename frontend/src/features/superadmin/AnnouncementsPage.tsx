import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Megaphone, Pencil, Trash2 } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { Announcement, Paged } from "@/lib/types";
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";
import { SuperAdminNav } from "@/components/shell/SuperAdminNav";

const EMPTY = { title: "", body: "", enabled: true };

export default function AnnouncementsPage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState(EMPTY);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const list = useQuery({
    queryKey: ["platform-announcements"],
    queryFn: () => api<Paged<Announcement>>("/platform/announcements?limit=50")
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["platform-announcements"] });
  };

  function flash() {
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  }

  const save = useMutation({
    mutationFn: () =>
      editingId
        ? api<Announcement>(`/platform/announcements/${editingId}`, {
            method: "PATCH",
            body: { title: form.title, body: form.body, enabled: form.enabled }
          })
        : api<Announcement>("/platform/announcements", {
            method: "POST",
            body: form
          }),
    onSuccess: () => {
      setError(null);
      setForm(EMPTY);
      setEditingId(null);
      flash();
      invalidate();
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not save announcement.")
  });

  const remove = useMutation({
    mutationFn: (id: string) =>
      api<void>(`/platform/announcements/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setError(null);
      invalidate();
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not delete announcement.")
  });

  const toggleEnabled = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api<Announcement>(`/platform/announcements/${id}`, {
        method: "PATCH",
        body: { enabled }
      }),
    onSuccess: () => {
      setError(null);
      invalidate();
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not update announcement.")
  });

  const valid = form.title.trim().length > 0 && form.body.trim().length > 0;

  return (
    <DashboardShell workspaceLabel="Nuavantra Tech platform">
      <SuperAdminNav />
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Announcements</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Shown inside every agency dashboard. Platform-wide messages only — no agency data.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <div className="flex items-center gap-2">
            <Megaphone className="h-5 w-5 text-brand-600 dark:text-brand-400" aria-hidden />
            <CardTitle>{editingId ? "Edit announcement" : "New announcement"}</CardTitle>
          </div>
          <CardDescription>Title ≤160 chars, body ≤2000 chars.</CardDescription>
          <form
            className="mt-4 space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (valid) save.mutate();
            }}
          >
            {saved && (
              <Alert variant="success">Saved. Agencies see it on their next load.</Alert>
            )}
            {error && <Alert variant="error">{error}</Alert>}
            <div>
              <Label htmlFor="ann-title">Title</Label>
              <Input
                id="ann-title"
                data-testid="ann-title"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                maxLength={160}
                required
                className="mt-1"
              />
            </div>
            <div>
              <Label htmlFor="ann-body">Body</Label>
              <textarea
                id="ann-body"
                data-testid="ann-body"
                className="mt-1 min-h-[110px] w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
                value={form.body}
                onChange={(e) => setForm({ ...form, body: e.target.value })}
                maxLength={2000}
                required
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
                className="h-4 w-4 rounded border-slate-300"
              />
              Enabled (visible to agencies)
            </label>
            <div className="flex gap-2">
              <Button type="submit" disabled={!valid || save.isPending}>
                {save.isPending ? "Saving…" : editingId ? "Update" : "Publish"}
              </Button>
              {editingId && (
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => {
                    setEditingId(null);
                    setForm(EMPTY);
                  }}
                >
                  Cancel
                </Button>
              )}
            </div>
          </form>
        </Card>

        <Card>
          <CardTitle>Published announcements</CardTitle>
          <div className="mt-4">
            {list.isLoading ? (
              <LoadingBlock label="Loading announcements…" />
            ) : list.isError ? (
              <PageError
                message="Could not load announcements."
                onRetry={() => void list.refetch()}
              />
            ) : (list.data?.items.length ?? 0) === 0 ? (
              <p className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700">
                Nothing published yet.
              </p>
            ) : (
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {list.data!.items.map((a) => (
                  <li key={a.id} className="py-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-slate-800 dark:text-slate-200">
                          {a.title}
                          {a.enabled ? (
                            <Badge variant="success">enabled</Badge>
                          ) : (
                            <Badge variant="neutral">hidden</Badge>
                          )}
                        </p>
                        <p className="mt-1 whitespace-pre-wrap text-sm text-slate-500">
                          {a.body}
                        </p>
                        <p className="mt-1 text-xs text-slate-400">
                          {formatDateTime(a.createdAt)}
                        </p>
                      </div>
                      <div className="flex shrink-0 gap-1">
                        <Button
                          size="sm"
                          variant="secondary"
                          aria-label={`Edit ${a.title}`}
                          onClick={() => {
                            setEditingId(a.id);
                            setForm({ title: a.title, body: a.body, enabled: a.enabled });
                          }}
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden />
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          aria-label={a.enabled ? `Hide ${a.title}` : `Show ${a.title}`}
                          onClick={() =>
                            toggleEnabled.mutate({ id: a.id, enabled: !a.enabled })
                          }
                          disabled={toggleEnabled.isPending}
                        >
                          {a.enabled ? "Hide" : "Show"}
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          aria-label={`Delete ${a.title}`}
                          onClick={() => {
                            if (window.confirm(`Delete announcement "${a.title}"?`)) {
                              remove.mutate(a.id);
                            }
                          }}
                          disabled={remove.isPending}
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden />
                        </Button>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>
    </DashboardShell>
  );
}
