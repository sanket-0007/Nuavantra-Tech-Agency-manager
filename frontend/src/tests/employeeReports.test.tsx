import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import EmployeeReportsPage from "@/features/employee/EmployeeReportsPage";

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

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    me: {
      user: { uid: "emp1", email: "emp@x.com", displayName: "Eve", role: "employee" },
      agency: { id: "ag1", name: "Test Agency", status: "active" }
    },
    signOut: vi.fn(),
    loadMe: vi.fn()
  })
}));

const today = new Date().toISOString().slice(0, 10);

const existingReport = {
  id: "r1",
  authorUid: "emp1",
  date: today,
  content: "Shipped Kanban DnD",
  clientId: null,
  reviewComment: "",
  reviewedBy: null,
  reviewedAt: null,
  status: "awaiting_review",
  createdAt: "2026-12-08T18:00:00Z",
  updatedAt: "2026-12-08T18:00:00Z"
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/employee/reports"]}>
        <EmployeeReportsPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

function mockApi(
  {
    reports = [] as Array<Record<string, unknown>>,
    entries = [] as Array<Record<string, unknown>>,
    summary = 0
  }: {
    reports?: Array<Record<string, unknown>>;
    entries?: Array<Record<string, unknown>>;
    summary?: number;
  } = {}
) {
  apiMock.mockImplementation((path: string, opts?: { method?: string; body?: unknown }) => {
    if (path.startsWith("/daily-reports") && opts?.method === "PATCH") {
      return Promise.resolve({ ...existingReport, ...(opts.body as object) });
    }
    if (path.startsWith("/daily-reports") && opts?.method === "POST") {
      return Promise.resolve({ ...existingReport, ...(opts.body as object), id: "r2" });
    }
    if (path.startsWith("/daily-reports")) return Promise.resolve({ items: reports, nextCursor: null });
    if (opts?.method === "POST" && path === "/time-entries") {
      return Promise.resolve({ id: "e-new", ...(opts.body as object) });
    }
    if (opts?.method === "DELETE" && path.startsWith("/time-entries/")) {
      return Promise.resolve(undefined);
    }
    if (path.startsWith("/time-entries/summary")) {
      return Promise.resolve({ totalHours: summary, scopedTo: "emp1" });
    }
    if (path.startsWith("/time-entries")) {
      return Promise.resolve({ items: entries, nextCursor: null });
    }
    return Promise.resolve({});
  });
}

describe("EmployeeReportsPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
  });

  it("shows today's report with edit + review state", async () => {
    mockApi({ reports: [existingReport] });
    renderPage();
    const view = await screen.findByTestId("report-view");
    expect(view).toHaveTextContent("Shipped Kanban DnD");
    expect(view).toHaveTextContent("Awaiting review");
    fireEvent.click(screen.getByTestId("report-edit"));
    expect(await screen.findByTestId("report-form")).toBeInTheDocument();
  });

  it("creates a report when none exists today", async () => {
    mockApi({ reports: [] });
    renderPage();
    const form = await screen.findByTestId("report-form");
    expect(form).toBeInTheDocument();
    fireEvent.change(screen.getByTestId("report-content-input"), {
      target: { value: "Fixed the flaky test" }
    });
    fireEvent.click(screen.getByTestId("report-submit"));
    await waitFor(() => {
      const post = apiMock.mock.calls.find(
        ([p, o]) => p === "/daily-reports" && o?.method === "POST"
      );
      expect(post).toBeTruthy();
      expect(post![1].body.content).toBe("Fixed the flaky test");
      expect(post![1].body.date).toBe(today);
    });
  });

  it("surfaces a server error on save (e.g. duplicate day)", async () => {
    mockApi({ reports: [] });
    apiMock.mockImplementation((path: string, opts?: { method?: string }) => {
      if (path.startsWith("/daily-reports") && opts?.method === "POST") {
        return Promise.reject(new Error("You already have a report for that date — edit it instead."));
      }
      if (path.startsWith("/daily-reports")) return Promise.resolve({ items: [], nextCursor: null });
      if (path.startsWith("/time-entries/summary")) return Promise.resolve({ totalHours: 0 });
      if (path.startsWith("/time-entries")) return Promise.resolve({ items: [], nextCursor: null });
      return Promise.resolve({});
    });
    renderPage();
    await screen.findByTestId("report-form");
    fireEvent.change(screen.getByTestId("report-content-input"), {
      target: { value: "x" }
    });
    fireEvent.click(screen.getByTestId("report-submit"));
    expect(await screen.findByText(/already have a report/i)).toBeInTheDocument();
  });

  it("shows the owner's review comment", async () => {
    mockApi({
      reports: [{ ...existingReport, status: "reviewed", reviewComment: "Nice work!" }]
    });
    renderPage();
    const review = await screen.findByTestId("report-review");
    expect(review).toHaveTextContent("Nice work!");
  });

  it("logs time and validates hours", async () => {
    mockApi({
      reports: [existingReport],
      entries: [
        { id: "e1", uid: "emp1", date: today, hours: 2.5, note: "DnD polish",
          clientId: null, taskId: null, createdAt: null, updatedAt: null }
      ],
      summary: 2.5
    });
    renderPage();
    // wait for the entries to actually render (list exists while loading)
    expect(await screen.findByText(/· 2\.5h/)).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("toggle-time-form"));
    await screen.findByTestId("time-form");
    fireEvent.change(screen.getByTestId("time-hours"), { target: { value: "99" } });
    // submit the form directly: jsdom's native max=24 blocks the click path
    fireEvent.submit(screen.getByTestId("time-form"));
    expect(await screen.findByText(/between 0 and 24/i)).toBeInTheDocument();

    fireEvent.change(screen.getByTestId("time-hours"), { target: { value: "3" } });
    fireEvent.change(screen.getByTestId("time-note"), { target: { value: "review fixes" } });
    fireEvent.click(screen.getByTestId("time-submit"));
    await waitFor(() => {
      const post = apiMock.mock.calls.find(
        ([p, o]) => p === "/time-entries" && o?.method === "POST"
      );
      expect(post).toBeTruthy();
      expect(post![1].body.hours).toBe(3);
    });
  });

  it("deletes a time entry", async () => {
    mockApi({
      reports: [existingReport],
      entries: [
        { id: "e1", uid: "emp1", date: today, hours: 1, note: "",
          clientId: null, taskId: null, createdAt: null, updatedAt: null }
      ]
    });
    renderPage();
    await screen.findByText(/· 1h/);
    fireEvent.click(screen.getByLabelText("Delete entry " + today));
    await waitFor(() => {
      expect(apiMock).toHaveBeenCalledWith(
        "/time-entries/e1",
        expect.objectContaining({ method: "DELETE" })
      );
    });
  });
});
