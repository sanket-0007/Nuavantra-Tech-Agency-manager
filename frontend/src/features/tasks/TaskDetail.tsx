import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { History, MessageSquare, Plus, Trash2, X } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LoadingBlock } from "@/components/shell/DashboardShell";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { BoardStatus, Paged, Task, TaskCommentT, TaskPriority } from "@/lib/types";

const PRIORITIES: TaskPriority[] = ["low", "medium", "high", "urgent"];

export function TaskDetail({
  task,
  statuses,
  employees,
  onClose,
  canManageBoard = false
}: {
  task: Task;
  statuses: BoardStatus[];
  employees: { uid: string; displayName: string | null; email: string }[];
  onClose: () => void;
  canManageBoard?: boolean;
}) {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [newCheck, setNewCheck] = useState("");
  const [showHistory, setShowHistory] = useState(false);

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["kanban"] });
    void queryClient.invalidateQueries({ queryKey: ["task", task.id] });
    void queryClient.invalidateQueries({ queryKey: ["task-comments", task.id] });
  };

  const patch = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<Task>(`/tasks/${task.id}`, { method: "PATCH", body: { ...body, expectedVersion: task.version } }),
    onSuccess: invalidate,
    onError: (e) => setError(e instanceof Error ? e.message : "Could not update task.")
  });

  const move = useMutation({
    mutationFn: (statusKey: string) =>
      api<Task>(`/tasks/${task.id}/move`, {
        method: "POST",
        body: { statusKey, expectedVersion: task.version }
      }),
    onSuccess: invalidate,
    onError: (e) => setError(e instanceof Error ? e.message : "Could not move task.")
  });

  const del = useMutation({
    mutationFn: () => api(`/tasks/${task.id}`, { method: "DELETE" }),
    onSuccess: onClose,
    onError: (e) => setError(e instanceof Error ? e.message : "Could not delete task.")
  });

  const comments = useQuery({
    queryKey: ["task-comments", task.id],
    queryFn: () => api<{ items: TaskCommentT[] }>(`/tasks/${task.id}/comments`)
  });

  const addComment = useMutation({
    mutationFn: () => api(`/tasks/${task.id}/comments`, { method: "POST", body: { body: comment } }),
    onSuccess: () => {
      setComment("");
      void comments.refetch();
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Could not post comment.")
  });

  const saveChecklist = useMutation({
    mutationFn: (items: { id?: string; text: string; done: boolean }[]) =>
      api<Task>(`/tasks/${task.id}/checklist`, { method: "PUT", body: { items } }),
    onSuccess: invalidate,
    onError: (e) => setError(e instanceof Error ? e.message : "Could not save checklist.")
  });

  const toggleCheck = (id: string) => {
    const items = task.checklist.map((c) =>
      c.id === id ? { ...c, done: !c.done } : { id: c.id, text: c.text, done: c.done }
    );
    saveChecklist.mutate(items);
  };

  const addCheck = () => {
    if (!newCheck.trim()) return;
    saveChecklist.mutate([
      ...task.checklist.map((c) => ({ id: c.id, text: c.text, done: c.done })),
      { text: newCheck.trim(), done: false }
    ]);
    setNewCheck("");
  };

  const employeesQ = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<Paged<{ uid: string; displayName: string | null; email: string }>>("/employees?limit=100"),
    initialData: employees.length
      ? { items: employees, nextCursor: null }
      : undefined
  });

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label={`Task: ${task.title}`}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex h-full w-full max-w-xl flex-col overflow-y-auto bg-white shadow-2xl dark:bg-slate-950">
        <header className="sticky top-0 flex items-start justify-between gap-3 border-b border-slate-200 bg-white/95 p-4 backdrop-blur dark:border-slate-800 dark:bg-slate-950/95">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={task.priority === "urgent" ? "danger" : task.priority === "high" ? "warning" : "neutral"}>
                {task.priority}
              </Badge>
              <Badge variant="neutral">v{task.version}</Badge>
              {task.recurrence && <Badge variant="default">{task.recurrence}</Badge>}
            </div>
            <h2 className="mt-1.5 text-lg font-semibold text-slate-900 dark:text-white">
              {task.title}
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Created {formatDate(task.createdAt)}
              {task.completedAt ? ` · done ${formatDate(task.completedAt)}` : ""}
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="Close task"
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </header>

        <div className="flex-1 space-y-5 p-4">
          {error && (
            <Alert variant="error">
              {error}{" "}
              <button className="font-semibold underline" onClick={() => setError(null)}>
                Dismiss
              </button>
            </Alert>
          )}

          {/* status + assignee + priority — the core controls */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <Label htmlFor="td-status">Status</Label>
              <select
                id="td-status"
                className="mt-1 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
                value={task.statusKey}
                onChange={(e) => move.mutate(e.target.value)}
                disabled={move.isPending}
              >
                {statuses.map((s) => (
                  <option key={s.key} value={s.key}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="td-assignee">Assignee</Label>
              <select
                id="td-assignee"
                className="mt-1 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
                value={task.assigneeUid || ""}
                onChange={(e) =>
                  patch.mutate({ assigneeUid: e.target.value || null })
                }
                disabled={patch.isPending}
              >
                <option value="">Unassigned</option>
                {(employeesQ.data?.items || []).map((u) => (
                  <option key={u.uid} value={u.uid}>
                    {u.displayName || u.email}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="td-recurrence">Repeat</Label>
              <select
                id="td-recurrence"
                className="mt-1 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
                value={task.recurrence || "none"}
                onChange={(e) => patch.mutate({ recurrence: e.target.value })}
                disabled={patch.isPending}
              >
                <option value="none">Never</option>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </div>
            <div>
              <Label htmlFor="td-priority">Priority</Label>
              <select
                id="td-priority"
                className="mt-1 h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
                value={task.priority}
                onChange={(e) => patch.mutate({ priority: e.target.value })}
                disabled={patch.isPending}
              >
                {PRIORITIES.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <Label htmlFor="td-title">Title</Label>
              <Input
                id="td-title"
                defaultValue={task.title}
                maxLength={300}
                onBlur={(e) => {
                  if (e.target.value.trim() && e.target.value !== task.title)
                    patch.mutate({ title: e.target.value.trim() });
                }}
              />
            </div>
            <div>
              <Label htmlFor="td-due">Due date</Label>
              <Input
                id="td-due"
                type="date"
                defaultValue={task.dueDate || ""}
                onChange={(e) => patch.mutate({ dueDate: e.target.value || null })}
              />
            </div>
          </div>

          <div>
            <Label htmlFor="td-desc">Description</Label>
            <textarea
              id="td-desc"
              rows={4}
              defaultValue={task.description}
              placeholder="What needs to happen?"
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              onBlur={(e) => {
                if (e.target.value !== task.description) patch.mutate({ description: e.target.value });
              }}
            />
          </div>

          {/* checklist */}
          <Card>
            <CardTitle className="flex items-center justify-between">
              <span>
                Checklist {task.checklistTotal > 0 && `(${task.checklistDone}/${task.checklistTotal})`}
              </span>
            </CardTitle>
            <ul className="mt-3 space-y-2">
              {task.checklist.map((c) => (
                <li key={c.id} className="flex items-center gap-2.5">
                  <input
                    type="checkbox"
                    checked={c.done}
                    onChange={() => toggleCheck(c.id)}
                    className="h-5 w-5 shrink-0 rounded border-slate-300"
                    aria-label={`Mark ${c.text}`}
                  />
                  <span className={c.done ? "text-sm text-slate-400 line-through" : "text-sm"}>
                    {c.text}
                  </span>
                </li>
              ))}
            </ul>
            <div className="mt-3 flex gap-2">
              <Input
                placeholder="Add a step…"
                value={newCheck}
                maxLength={200}
                onChange={(e) => setNewCheck(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addCheck();
                  }
                }}
                aria-label="New checklist item"
              />
              <Button size="sm" variant="secondary" onClick={addCheck} disabled={saveChecklist.isPending}>
                <Plus className="h-4 w-4" aria-hidden />
              </Button>
            </div>
          </Card>

          {/* comments */}
          <Card>
            <CardTitle className="flex items-center gap-2">
              <MessageSquare className="h-4 w-4" aria-hidden /> Comments
            </CardTitle>
            {comments.isLoading ? (
              <LoadingBlock label="Loading comments…" />
            ) : (
              <ul className="mt-3 space-y-3">
                {(comments.data?.items || []).map((c) => (
                  <li key={c.id} className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900">
                    <p className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                      {c.authorName} · {formatDate(c.createdAt)}
                    </p>
                    <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-200">
                      {c.body}
                    </p>
                  </li>
                ))}
                {(comments.data?.items.length ?? 0) === 0 && (
                  <li className="text-sm text-slate-500">No comments yet.</li>
                )}
              </ul>
            )}
            <div className="mt-3 flex gap-2">
              <Input
                placeholder="Write a comment…"
                value={comment}
                maxLength={4000}
                onChange={(e) => setComment(e.target.value)}
                aria-label="New comment"
              />
              <Button
                size="sm"
                onClick={() => addComment.mutate()}
                disabled={!comment.trim() || addComment.isPending}
              >
                Post
              </Button>
            </div>
          </Card>

          {/* version history */}
          <div>
            <button
              onClick={() => setShowHistory((v) => !v)}
              className="flex items-center gap-2 text-sm font-medium text-slate-600 hover:text-slate-900 dark:text-slate-300"
            >
              <History className="h-4 w-4" aria-hidden />
              Revision history ({task.versions.length})
            </button>
            {showHistory && (
              <ul className="mt-2 space-y-1.5 border-l-2 border-slate-200 pl-3 dark:border-slate-700">
                {task.versions.length === 0 && (
                  <li className="text-xs text-slate-500">No changes yet.</li>
                )}
                {[...task.versions].reverse().map((v, i) => (
                  <li key={`${v.at}-${i}`} className="text-xs text-slate-500">
                    {formatDate(v.at)} — {Object.entries(v.changes).map(([k, val]) => `${k}: ${val}`).join(", ")}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <footer className="sticky bottom-0 border-t border-slate-200 bg-white/95 p-4 backdrop-blur dark:border-slate-800 dark:bg-slate-950/95">
          <div className="flex items-center justify-between gap-3">
            <span className="text-xs text-slate-400">
              {canManageBoard ? "Board admin · " : ""}changes save automatically
            </span>
            <Button
              variant="ghost"
              className="text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
              onClick={() => {
                if (window.confirm(`Delete task "${task.title}"?`)) del.mutate();
              }}
              disabled={del.isPending}
            >
              <Trash2 className="h-4 w-4" aria-hidden /> Delete
            </Button>
          </div>
        </footer>
      </div>
    </div>
  );
}
