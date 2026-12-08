import { useRef, useState } from "react";
import { CalendarCheck, CheckSquare, GripVertical } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { BoardStatus, Task } from "@/lib/types";

const PRIORITY_VARIANT: Record<string, "default" | "success" | "warning" | "danger" | "neutral"> = {
  low: "neutral",
  medium: "default",
  high: "warning",
  urgent: "danger"
};

const COLUMN_TINT: Record<string, string> = {
  slate: "border-t-slate-400",
  blue: "border-t-blue-500",
  amber: "border-t-amber-500",
  emerald: "border-t-emerald-500",
  red: "border-t-red-500",
  violet: "border-t-violet-500",
  cyan: "border-t-cyan-500",
  rose: "border-t-rose-500"
};

export function TaskCard({
  task,
  onClick,
  onDragStart,
  dragging
}: {
  task: Task;
  onClick: () => void;
  onDragStart?: (e: React.DragEvent) => void;
  dragging?: boolean;
}) {
  const overdue =
    task.dueDate && !task.completedAt && new Date(task.dueDate) < new Date(new Date().toDateString());
  return (
    <li
      draggable={!!onDragStart}
      onDragStart={onDragStart}
      className={`card cursor-pointer p-3 transition-shadow hover:shadow-md ${
        dragging ? "opacity-40" : ""
      }`}
      onClick={onClick}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onClick();
        }
      }}
      role="button"
      tabIndex={0}
      aria-label={`Open task ${task.title}`}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-medium leading-snug text-slate-800 dark:text-slate-100">
          {task.title}
        </p>
        {onDragStart && (
          <GripVertical
            className="h-4 w-4 shrink-0 text-slate-300 dark:text-slate-600"
            aria-hidden
          />
        )}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <Badge variant={PRIORITY_VARIANT[task.priority] || "neutral"}>{task.priority}</Badge>
        {task.labels.slice(0, 3).map((l) => (
          <Badge key={l} variant="neutral">
            {l}
          </Badge>
        ))}
        {task.dueDate && (
          <span
            className={`inline-flex items-center gap-1 text-xs ${
              overdue ? "font-semibold text-red-600" : "text-slate-500"
            }`}
          >
            <CalendarCheck className="h-3.5 w-3.5" aria-hidden />
            {task.dueDate}
          </span>
        )}
        {task.checklistTotal > 0 && (
          <span className="inline-flex items-center gap-1 text-xs text-slate-500">
            <CheckSquare className="h-3.5 w-3.5" aria-hidden />
            {task.checklistDone}/{task.checklistTotal}
          </span>
        )}
        {task.versions.length > 0 && (
          <span className="text-xs text-slate-400">v{task.version}</span>
        )}
      </div>
      {task.assigneeUid && (
        <p className="mt-2 truncate text-xs text-slate-500">👤 {task.assigneeUid}</p>
      )}
    </li>
  );
}

/**
 * Kanban board.
 * - Desktop: HTML5 drag & drop between columns.
 * - Mobile: horizontally swipeable columns (CSS scroll-snap), big touch targets.
 */
export function KanbanBoard({
  statuses,
  columns,
  onOpenTask,
  onMoveTask,
  readOnly = false
}: {
  statuses: BoardStatus[];
  columns: Record<string, Task[]>;
  onOpenTask: (task: Task) => void;
  onMoveTask: (taskId: string, statusKey: string) => void;
  readOnly?: boolean;
}) {
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  const scrollerRef = useRef<HTMLDivElement>(null);

  return (
    <div
      ref={scrollerRef}
      className="-mx-4 flex snap-x snap-mandatory gap-4 overflow-x-auto px-4 pb-4 sm:mx-0 sm:px-0"
      data-testid="kanban-scroller"
      style={{ scrollbarWidth: "thin" }}
    >
      {statuses.map((status) => {
        const tasks = columns[status.key] || [];
        return (
          <section
            key={status.key}
            data-column={status.key}
            className={`w-[85vw] max-w-[340px] shrink-0 snap-start rounded-xl border border-slate-200 border-t-4 ${
              COLUMN_TINT[status.color] || "border-t-slate-400"
            } bg-slate-100/70 p-3 dark:border-slate-800 dark:bg-slate-900/50 sm:w-[320px] ${
              dropTarget === status.key ? "ring-2 ring-brand-500" : ""
            }`}
            onDragOver={(e) => {
              if (readOnly) return;
              e.preventDefault();
              setDropTarget(status.key);
            }}
            onDragLeave={() => setDropTarget((t) => (t === status.key ? null : t))}
            onDrop={(e) => {
              e.preventDefault();
              setDropTarget(null);
              if (readOnly) return;
              const id = e.dataTransfer.getData("text/task-id") || draggingId;
              if (id) onMoveTask(id, status.key);
              setDraggingId(null);
            }}
          >
            <header className="mb-3 flex items-center justify-between px-1">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                {status.label}
              </h3>
              <span className="rounded-full bg-white px-2 py-0.5 text-xs font-medium text-slate-500 dark:bg-slate-800 dark:text-slate-400">
                {tasks.length}
              </span>
            </header>
            <ul className="min-h-[120px] space-y-2.5">
              {tasks.map((t) => (
                <TaskCard
                  key={t.id}
                  task={t}
                  dragging={draggingId === t.id}
                  onClick={() => onOpenTask(t)}
                  onDragStart={
                    readOnly
                      ? undefined
                      : (e) => {
                          e.dataTransfer.setData("text/task-id", t.id);
                          e.dataTransfer.effectAllowed = "move";
                          setDraggingId(t.id);
                        }
                  }
                />
              ))}
              {tasks.length === 0 && (
                <li className="rounded-lg border border-dashed border-slate-300 px-3 py-6 text-center text-xs text-slate-400 dark:border-slate-700">
                  {readOnly ? "Nothing here" : "Drop tasks here"}
                </li>
              )}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
