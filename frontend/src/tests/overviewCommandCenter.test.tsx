import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import OverviewCommandCenter from "@/features/admin/OverviewCommandCenter";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api", () => ({
  api: apiMock,
  apiUrl: vi.fn((p: string) => `/api/v1${p}`),
  ApiError: class ApiError extends Error {
    code: string;
    status: number;
    constructor(message: string, code = "UNKNOWN", status = 500) {
      super(message);
      this.code = code;
      this.status = status;
    }
  }
}));

// recharts renders zero-size SVGs in jsdom — stub the charts to plain divs
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children?: unknown }) => (
    <div data-testid="chart-stub">{children as never}</div>
  ),
  ComposedChart: () => <div />,
  BarChart: () => <div />,
  LineChart: () => <div />,
  Line: () => <div />,
  Bar: () => <div />,
  XAxis: () => <div />,
  YAxis: () => <div />,
  CartesianGrid: () => <div />,
  Tooltip: () => <div />,
  Legend: () => <div />
}));

const overview = {
  cards: {
    totalClients: 4,
    activeClients: 3,
    totalTasks: 9,
    tasksInProgress: 2,
    completedThisWeek: 5,
    spendThisMonth: 1250.5,
    hoursThisMonth: 38.5,
    overdueTasks: 2,
    awaitingApproval: 1,
    employeesWorkingNow: 1
  },
  charts: {
    tasksByStatus: [
      { key: "todo", label: "To do", count: 4 },
      { key: "in_progress", label: "In progress", count: 2 },
      { key: "done", label: "Done", count: 3 }
    ],
    workload: [{ uid: "u1", name: "Priya", activeTasks: 3 }],
    clientProgress: [{ clientId: "c1", name: "Acme Co", completed: 2, total: 5 }],
    monthly: [
      { month: "2026-11", impressions: 8000, clicks: 200, leads: 12, spend: 300 },
      { month: "2026-12", impressions: 10000, clicks: 250, leads: 15, spend: 500 }
    ],
    approvals: { byResponse: { approved: 6, changes_requested: 2 }, avgTurnaroundDays: 1.5 }
  },
  alerts: {
    overdueTasks: [
      {
        id: "t1",
        title: "Landing page",
        clientId: "c1",
        assigneeUid: "u1",
        statusKey: "todo",
        dueDate: "2026-12-01",
        priority: "high"
      },
      {
        id: "t2",
        title: "Ad creatives",
        clientId: null,
        assigneeUid: null,
        statusKey: "in_progress",
        dueDate: "2026-12-03",
        priority: "medium"
      }
    ],
    staleApprovals: [
      { id: "a1", title: "Homepage copy", clientId: "c1", daysWaiting: 3, channel: "email" }
    ],
    idleEmployees: [
      { uid: "u2", name: "Rahul", state: "working", updatedAt: "2026-12-08T10:00:00Z" }
    ],
    inactiveClients: [{ clientId: "c9", name: "Dormant Co" }],
    missingReports: [{ uid: "u3", name: "Sara" }]
  },
  teamBoard: [
    {
      uid: "u1",
      name: "Priya",
      state: "working",
      taskId: "t1",
      taskTitle: "Landing page",
      clientName: "Acme Co",
      statusKey: "in_progress",
      updatedAt: new Date().toISOString(),
      fresh: true
    },
    {
      uid: "u2",
      name: "Rahul",
      state: "paused",
      taskId: null,
      taskTitle: null,
      clientName: null,
      statusKey: null,
      updatedAt: "2026-12-08T09:00:00Z",
      fresh: false
    },
    {
      uid: "u9",
      name: "Ghost",
      state: "offline",
      taskId: null,
      taskTitle: null,
      clientName: null,
      statusKey: null,
      updatedAt: null,
      fresh: false
    }
  ],
  generatedAt: "2026-12-08T12:00:00Z",
  statsUpdatedAt: "2026-12-08T11:58:00Z"
};

function renderCenter() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } }
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <OverviewCommandCenter />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  apiMock.mockReset();
  apiMock.mockResolvedValue(overview);
});

describe("OverviewCommandCenter", () => {
  it("renders KPI tiles from real aggregates", async () => {
    renderCenter();
    expect(await screen.findByTestId("overview-command-center")).toBeInTheDocument();
    expect(screen.getByTestId("kpi-clients")).toHaveTextContent("4");
    expect(screen.getByTestId("kpi-in-progress")).toHaveTextContent("2");
    expect(screen.getByTestId("kpi-overdue")).toHaveTextContent("2");
    expect(screen.getByTestId("kpi-awaiting-approval")).toHaveTextContent("1");
    expect(screen.getByTestId("kpi-done-this-week")).toHaveTextContent("5");
    expect(screen.getByTestId("kpi-working-now")).toHaveTextContent("1");
    expect(screen.getByTestId("kpi-spend-this-month")).toHaveTextContent("1,251");
    expect(screen.getByTestId("kpi-hours-this-month")).toHaveTextContent("38.5");
    expect(apiMock).toHaveBeenCalledWith("/stats/overview");
  });

  it("lists every alert section with counts", async () => {
    renderCenter();
    await screen.findByTestId("alerts-panel");
    expect(screen.getByText("Overdue tasks")).toBeInTheDocument();
    expect(screen.getByText("Approvals waiting > 48h")).toBeInTheDocument();
    expect(screen.getByText("Idle teammates")).toBeInTheDocument();
    expect(screen.getByText("Clients with no activity")).toBeInTheDocument();
    expect(screen.getByText("Missing daily reports today")).toBeInTheDocument();
    const panel = screen.getByTestId("alerts-panel");
    expect(panel).toHaveTextContent("Landing page (due 2026-12-01)");
    expect(panel).toHaveTextContent("Homepage copy — 3d");
    expect(panel).toHaveTextContent("Dormant Co");
    expect(panel).toHaveTextContent("Sara");
    expect(panel).toHaveTextContent("Rahul — working");
  });

  it("shows the all-clear state when there are no alerts", async () => {
    apiMock.mockResolvedValue({
      ...overview,
      alerts: {
        overdueTasks: [],
        staleApprovals: [],
        idleEmployees: [],
        inactiveClients: [],
        missingReports: []
      }
    });
    renderCenter();
    expect(await screen.findByTestId("alerts-all-clear")).toBeInTheDocument();
    expect(screen.queryByTestId("alerts-panel")).not.toBeInTheDocument();
  });

  it("renders the live team board excluding offline members", async () => {
    renderCenter();
    const board = await screen.findByTestId("team-board");
    expect(board).toHaveTextContent("Priya");
    expect(board).toHaveTextContent("Landing page · Acme Co");
    expect(board).toHaveTextContent("Rahul");
    expect(board).toHaveTextContent("No active task");
    expect(board).not.toHaveTextContent("Ghost");
  });

  it("renders chart sections with real series", async () => {
    renderCenter();
    await screen.findByTestId("tasks-by-status");
    expect(screen.getByTestId("tasks-by-status")).toHaveTextContent("To do");
    expect(screen.getByTestId("workload")).toHaveTextContent("Priya");
    expect(screen.getByTestId("client-progress")).toHaveTextContent("Acme Co (2/5)");
    expect(screen.getByTestId("monthly-chart")).toBeInTheDocument();
    expect(screen.getByTestId("approval-turnaround")).toHaveTextContent("1.5d");
    expect(screen.getByTestId("approval-turnaround")).toHaveTextContent("changes requested");
  });

  it("rebuild posts to /stats/rebuild and confirms", async () => {
    apiMock.mockImplementation((path: string) =>
      path === "/stats/rebuild" ? Promise.resolve({ ok: true }) : Promise.resolve(overview)
    );
    renderCenter();
    fireEvent.click(await screen.findByRole("button", { name: /rebuild stats/i }));
    await waitFor(() => expect(screen.getByTestId("rebuilt-ok")).toBeInTheDocument());
    expect(apiMock).toHaveBeenCalledWith("/stats/rebuild", { method: "POST" });
  });

  it("shows a retryable error state when the overview fails", async () => {
    apiMock.mockRejectedValue(new Error("boom"));
    renderCenter();
    expect(await screen.findByTestId("overview-error")).toHaveTextContent(
      "Could not load the overview."
    );
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(apiMock).toHaveBeenCalledTimes(2));
  });
});
