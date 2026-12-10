import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { KanbanBoard } from "@/features/tasks/KanbanBoard";
import type { BoardStatus, Task } from "@/lib/types";

const STATUSES: BoardStatus[] = [
  { key: "todo", label: "To do", color: "slate", position: 0 },
  { key: "in_progress", label: "In progress", color: "blue", position: 1 },
  { key: "review", label: "Review", color: "amber", position: 2 },
  { key: "done", label: "Done", color: "emerald", position: 3 }
];

function makeTask(id: string, title: string, statusKey: string): Task {
  return {
    id,
    title,
    description: "",
    statusKey,
    position: 1,
    priority: "medium",
    labels: [],
    checklist: [],
    checklistDone: 0,
    checklistTotal: 0,
    version: 1,
    versions: [],
    createdBy: "u1",
    isDeleted: false
  };
}

const COLUMNS: Record<string, Task[]> = {
  todo: [makeTask("t1", "Write brief", "todo")],
  in_progress: [makeTask("t2", "Design hero", "in_progress")],
  review: [],
  done: [makeTask("t3", "Kickoff", "done")]
};

function renderBoard(onMove = vi.fn(), onOpen = vi.fn()) {
  render(
    <MemoryRouter>
      <KanbanBoard statuses={STATUSES} columns={COLUMNS} onOpenTask={onOpen} onMoveTask={onMove} />
    </MemoryRouter>
  );
  return { onMove, onOpen };
}

describe("KanbanBoard", () => {
  it("renders all columns with their tasks and counts", () => {
    renderBoard();
    expect(screen.getByText("To do")).toBeInTheDocument();
    expect(screen.getByText("In progress")).toBeInTheDocument();
    expect(screen.getByText("Write brief")).toBeInTheDocument();
    expect(screen.getByText("Design hero")).toBeInTheDocument();
    expect(screen.getByText("Kickoff")).toBeInTheDocument();
    // counts: todo=1, review=0 shown as badge
    expect(screen.getByText("0")).toBeInTheDocument();
  });

  it("opens a task on click", () => {
    const { onOpen } = renderBoard();
    fireEvent.click(screen.getByLabelText("Open task Write brief"));
    expect(onOpen).toHaveBeenCalledWith(expect.objectContaining({ id: "t1" }));
  });

  it("moves a task via HTML5 drag & drop", () => {
    const { onMove } = renderBoard();
    const card = screen.getByLabelText("Open task Write brief");
    fireEvent.dragStart(card, { dataTransfer: { setData: vi.fn(), getData: () => "t1", effectAllowed: "" } });
    const doneColumn = document.querySelector('[data-column="done"]')!;
    fireEvent.dragOver(doneColumn);
    fireEvent.drop(doneColumn, { dataTransfer: { setData: vi.fn(), getData: () => "t1" } });
    expect(onMove).toHaveBeenCalledWith("t1", "done");
  });

  it("shows empty state for columns without tasks", () => {
    renderBoard();
    expect(screen.getByText("Drop tasks here")).toBeInTheDocument();
  });
});
