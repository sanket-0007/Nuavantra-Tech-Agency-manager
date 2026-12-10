import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { EmployeePage } from "@/features/employee/EmployeeTabBar";
import { KanbanBoard } from "@/features/tasks/KanbanBoard";
import { TaskDetail } from "@/features/tasks/TaskDetail";
import { api } from "@/lib/api";
import type { KanbanBoardData, Paged, Task } from "@/lib/types";

/** Employee Kanban — same board, swipe-first on phones, no board-admin controls. */
export default function EmployeeTasksPage() {
  const queryClient = useQueryClient();
  const [openTask, setOpenTask] = useState<Task | null>(null);
  const [newOpen, setNewOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);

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
    mutationFn: () => api<Task>("/tasks", { method: "POST", body: { title: title.trim() } }),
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

  const statuses = kanban.data?.board.statuses ?? [];

  return (
    <EmployeePage>
      <DashboardShell workspaceLabel="My tasks">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Tasks</h1>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              Swipe between columns · tap a card to open it.
            </p>
          </div>
          <Button onClick={() => setNewOpen((v) => !v)}>
            <Plus className="h-4 w-4" aria-hidden /> New task
          </Button>
        </div>

        {error && (
          <Alert variant="error" className="mb-4">
            {error}
          </Alert>
        )}

        {newOpen && (
          <Card className="mb-4">
            <CardTitle>New task</CardTitle>
            <CardDescription>It lands in "To do" — drag it from there.</CardDescription>
            <form
              className="mt-3 flex flex-wrap gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (title.trim()) create.mutate();
              }}
            >
              <div className="min-w-[220px] flex-1">
                <Label htmlFor="emp-new-task" className="sr-only">
                  Task title
                </Label>
                <Input
                  id="emp-new-task"
                  required
                  maxLength={300}
                  placeholder="What needs doing?"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={create.isPending}>
                Create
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
            onOpenTask={setOpenTask}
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
            employees={employees.data?.items ?? []}
            onClose={() => {
              setOpenTask(null);
              invalidate();
            }}
          />
        )}
      </DashboardShell>
    </EmployeePage>
  );
}
