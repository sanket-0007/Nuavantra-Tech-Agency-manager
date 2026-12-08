import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckSquare, Plus, Settings2, Users, X } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { AdminNav } from "@/components/shell/AdminNav";
import { KanbanBoard } from "@/features/tasks/KanbanBoard";
import { TaskDetail } from "@/features/tasks/TaskDetail";
import { api } from "@/lib/api";
import type { BoardStatus, KanbanBoardData, Paged, Task } from "@/lib/types";

const STATUS_COLORS = ["slate", "blue", "amber", "emerald", "red", "violet", "cyan", "rose"];

function StatusManager({
  statuses,
  onSaved
}: {
  statuses: BoardStatus[];
  onSaved: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [key, setKey] = useState("");
  const [label, setLabel] = useState("");
  const [color, setColor] = useState("slate");
  const [error, setError] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: () =>
      api("/board/statuses", { method: "POST", body: { key: key.trim(), label: label.trim(), color } }),
    onSuccess: () => {
      setOpen(false);
      setKey("");
      setLabel("");
      setError(null);
      onSaved();
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not add status.")
  });

  const remove = useMutation({
    mutationFn: (k: string) => api(`/board/statuses/${k}`, { method: "DELETE" }),
    onSuccess: onSaved,
    onError: (e) => setError(e instanceof Error ? e.message : "Could not delete status.")
  });

  return (
    <div className="mb-4">
      <Button size="sm" variant="secondary" onClick={() => setOpen((v) => !v)}>
        <Settings2 className="h-4 w-4" aria-hidden /> Manage statuses
      </Button>
      {open && (
        <Card className="mt-3">
          <CardTitle>Board statuses</CardTitle>
          <CardDescription>
            Add columns for your workflow. Default columns can't be removed while tasks use them.
          </CardDescription>
          {error && (
            <Alert variant="error" className="mt-3">
              {error}
            </Alert>
          )}
          <ul className="mt-3 space-y-2">
            {statuses.map((s) => (
              <li key={s.key} className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-sm">
                  <Badge variant="neutral">{s.key}</Badge> {s.label}
                  {s.system && <span className="text-xs text-slate-400">default</span>}
                </span>
                {!s.system && (
                  <Button
                    size="sm"
                    variant="ghost"
                    className="text-red-600"
                    onClick={() => {
                      if (window.confirm(`Delete status "${s.label}"?`)) remove.mutate(s.key);
                    }}
                  >
                    <X className="h-4 w-4" aria-hidden />
                  </Button>
                )}
              </li>
            ))}
          </ul>
          <form
            className="mt-4 grid gap-3 sm:grid-cols-[1fr_1fr_auto_auto]"
            onSubmit={(e) => {
              e.preventDefault();
              create.mutate();
            }}
          >
            <div>
              <Label htmlFor="st-key">Key (lowercase)</Label>
              <Input
                id="st-key"
                placeholder="blocked"
                pattern="[a-z][a-z0-9_]{0,39}"
                required
                className="mt-1"
                value={key}
                onChange={(e) => setKey(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="st-label">Label</Label>
              <Input
                id="st-label"
                placeholder="Blocked"
                required
                maxLength={40}
                className="mt-1"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="st-color">Colour</Label>
              <select
                id="st-color"
                className="mt-1 h-11 rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
                value={color}
                onChange={(e) => setColor(e.target.value)}
              >
                {STATUS_COLORS.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end">
              <Button type="submit" disabled={create.isPending}>
                Add
              </Button>
            </div>
          </form>
        </Card>
      )}
    </div>
  );
}

export default function AdminTasksPage() {
  const queryClient = useQueryClient();
  const [openTask, setOpenTask] = useState<Task | null>(null);
  const [newOpen, setNewOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [statusKey, setStatusKey] = useState("todo");
  const [error, setError] = useState<string | null>(null);
  const [selectMode, setSelectMode] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [bulkAssignee, setBulkAssignee] = useState("");

  const kanban = useQuery({
    queryKey: ["kanban"],
    queryFn: () => api<KanbanBoardData>("/tasks/board")
  });

  const employees = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<Paged<{ uid: string; displayName: string | null; email: string }>>(
      "/employees?limit=100"
    )
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["kanban"] });
    if (openTask) void queryClient.invalidateQueries({ queryKey: ["task", openTask.id] });
  };

  const create = useMutation({
    mutationFn: () =>
      api<Task>("/tasks", { method: "POST", body: { title: title.trim(), statusKey } }),
    onSuccess: (t) => {
      setNewOpen(false);
      setTitle("");
      setError(null);
      invalidate();
      setOpenTask(t);
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not create task.")
  });

  const move = useMutation({
    mutationFn: ({ id, st }: { id: string; st: string }) =>
      api(`/tasks/${id}/move`, { method: "POST", body: { statusKey: st } }),
    onSuccess: invalidate,
    onError: (e) => setError(e instanceof Error ? e.message : "Could not move task.")
  });

  const bulk = useMutation({
    mutationFn: () =>
      api<{ count: number }>("/tasks/bulk-assign", {
        method: "POST",
        body: { taskIds: [...selected], assigneeUid: bulkAssignee || null }
      }),
    onSuccess: () => {
      setSelected(new Set());
      setSelectMode(false);
      setBulkAssignee("");
      invalidate();
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not assign tasks.")
  });

  const statuses = kanban.data?.board.statuses ?? [];
  const employeeList = useMemo(
    () => employees.data?.items ?? [],
    [employees.data]
  );

  return (
    <DashboardShell workspaceLabel="Tasks">
      <AdminNav />
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Tasks & Kanban</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Drag cards between columns on desktop — swipe horizontally on mobile.
            {kanban.data ? ` ${kanban.data.total} live task(s).` : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            onClick={() => setSelectMode((v) => !v)}
            aria-pressed={selectMode}
          >
            <CheckSquare className="h-4 w-4" aria-hidden /> {selectMode ? "Cancel select" : "Select"}
          </Button>
          <Button onClick={() => setNewOpen((v) => !v)}>
            <Plus className="h-4 w-4" aria-hidden /> New task
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="error" className="mb-4">
          {error}
        </Alert>
      )}

      {selectMode && (
        <Card className="mb-4">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <Label htmlFor="bulk-assignee">Assign {selected.size} selected task(s) to</Label>
              <select
                id="bulk-assignee"
                className="mt-1 h-11 rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
                value={bulkAssignee}
                onChange={(e) => setBulkAssignee(e.target.value)}
              >
                <option value="">— choose —</option>
                {employeeList.map((u) => (
                  <option key={u.uid} value={u.uid}>
                    {u.displayName || u.email}
                  </option>
                ))}
              </select>
            </div>
            <Button onClick={() => bulk.mutate()} disabled={!selected.size || bulk.isPending}>
              <Users className="h-4 w-4" aria-hidden /> Assign
            </Button>
            <span className="text-sm text-slate-500">Tap cards to select.</span>
          </div>
        </Card>
      )}

      <StatusManager statuses={statuses} onSaved={invalidate} />

      {newOpen && (
        <Card className="mb-4">
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (title.trim()) create.mutate();
            }}
          >
            <div className="min-w-[220px] flex-1">
              <Label htmlFor="new-task-title">Task title *</Label>
              <Input
                id="new-task-title"
                required
                maxLength={300}
                placeholder="Design the hero section"
                className="mt-1"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="new-task-status">Column</Label>
              <select
                id="new-task-status"
                className="mt-1 h-11 rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
                value={statusKey}
                onChange={(e) => setStatusKey(e.target.value)}
              >
                {statuses.map((s) => (
                  <option key={s.key} value={s.key}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? "Creating…" : "Create"}
            </Button>
            <Button type="button" variant="secondary" onClick={() => setNewOpen(false)}>
              Cancel
            </Button>
          </form>
        </Card>
      )}

      {kanban.isLoading ? (
        <LoadingBlock label="Loading board…" />
      ) : kanban.isError ? (
        <PageError message="Could not load the board." onRetry={() => void kanban.refetch()} />
      ) : (
        <KanbanBoard
          statuses={statuses}
          columns={kanban.data?.columns ?? {}}
          onOpenTask={(t) => {
            if (selectMode) {
              setSelected((prev) => {
                const next = new Set(prev);
                if (next.has(t.id)) next.delete(t.id);
                else next.add(t.id);
                return next;
              });
            } else {
              setOpenTask(t);
            }
          }}
          onMoveTask={(id, st) => move.mutate({ id, st })}
        />
      )}

      {openTask && (
        <TaskDetail
          task={
            kanban.data
              ? Object.values(kanban.data.columns)
                  .flat()
                  .find((t) => t.id === openTask.id) || openTask
              : openTask
          }
          statuses={statuses}
          employees={employeeList}
          canManageBoard
          onClose={() => {
            setOpenTask(null);
            invalidate();
          }}
        />
      )}
    </DashboardShell>
  );
}
