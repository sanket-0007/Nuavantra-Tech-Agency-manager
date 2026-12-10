import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import AdminReportsPage from "@/features/admin/AdminReportsPage";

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
      user: { uid: "admin1", email: "admin@x.com", displayName: "Ada", role: "agencyAdmin" },
      agency: { id: "ag1", name: "Test Agency", status: "active" }
    },
    signOut: vi.fn(),
    loadMe: vi.fn()
  })
}));

const reportA = {
  id: "r1",
  authorUid: "emp1",
  date: "2026-12-08",
  content: "Shipped the import preview",
  clientId: null,
  reviewComment: "",
  reviewedBy: null,
  reviewedAt: null,
  status: "awaiting_review",
  createdAt: "2026-12-08T18:00:00Z",
  updatedAt: "2026-12-08T18:00:00Z"
};

const reviewedReport = {
  ...reportA,
  id: "r2",
  authorUid: "emp2",
  content: "Fixed the index bug",
  status: "reviewed",
  reviewComment: "Great catch."
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/admin/reports"]}>
        <AdminReportsPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

function mockApi() {
  apiMock.mockImplementation((path: string, opts?: { method?: string; body?: unknown }) => {
    if (path.startsWith("/daily-reports") && opts?.method === "POST") {
      return Promise.resolve({ ...reportA, ...(opts.body as object) });
    }
    if (path.startsWith("/daily-reports")) {
      return Promise.resolve({ items: [reportA, reviewedReport], nextCursor: null });
    }
    if (path.startsWith("/employees")) {
      return Promise.resolve({
        items: [
          { uid: "emp1", displayName: "Eve", email: "eve@x.com", role: "employee",
            status: "active", permissions: {} },
          { uid: "emp2", displayName: "Sam", email: "sam@x.com", role: "employee",
            status: "active", permissions: {} }
        ],
        nextCursor: null
      });
    }
    if (path.startsWith("/time-entries")) {
      return Promise.resolve({
        items: [
          { id: "e1", uid: "emp1", date: "2026-12-08", hours: 3, note: "",
            clientId: null, taskId: null, createdAt: null, updatedAt: null },
          { id: "e2", uid: "emp1", date: "2026-12-07", hours: 2.5, note: "",
            clientId: null, taskId: null, createdAt: null, updatedAt: null },
          { id: "e3", uid: "emp2", date: "2026-12-08", hours: 1, note: "",
            clientId: null, taskId: null, createdAt: null, updatedAt: null }
        ],
        nextCursor: null
      });
    }
    return Promise.resolve({});
  });
}

describe("AdminReportsPage", () => {
  beforeEach(() => {
    apiMock.mockReset();
  });

  it("lists team reports with review status", async () => {
    mockApi();
    renderPage();
    const list = await screen.findByTestId("report-list");
    expect(list).toHaveTextContent("Shipped the import preview");
    expect(list).toHaveTextContent("Fixed the index bug");
    expect(screen.getByText("Awaiting review")).toBeInTheDocument();
    expect(screen.getAllByText("Reviewed").length).toBeGreaterThanOrEqual(1);
    // authors rendered by name, not raw uid (name also appears in the filter)
    expect(screen.getAllByText("Eve").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Sam").length).toBeGreaterThanOrEqual(1);
  });

  it("shows per-person time totals", async () => {
    mockApi();
    renderPage();
    const team = await screen.findByTestId("team-time");
    expect(team).toHaveTextContent("Eve");
    expect(team).toHaveTextContent("5.5h"); // 3 + 2.5
    expect(team).toHaveTextContent("Sam");
    expect(team).toHaveTextContent("1h");
  });

  it("sends a review comment for an awaiting report", async () => {
    mockApi();
    renderPage();
    await screen.findByTestId("report-list");
    const form = await screen.findByTestId("review-form-r1");
    fireEvent.change(form.querySelector("textarea")!, {
      target: { value: "Add the metrics you touched next time." }
    });
    fireEvent.click(screen.getByTestId("review-submit-r1"));
    await waitFor(() => {
      const post = apiMock.mock.calls.find(
        ([p, o]) => p === "/daily-reports/r1/review" && o?.method === "POST"
      );
      expect(post).toBeTruthy();
      expect(post![1].body.comment).toBe("Add the metrics you touched next time.");
    });
  });

  it("blocks empty review comments", async () => {
    mockApi();
    renderPage();
    await screen.findByTestId("report-list");
    fireEvent.click(screen.getByTestId("review-submit-r1"));
    expect(await screen.findByText(/write a comment first/i)).toBeInTheDocument();
    const post = apiMock.mock.calls.find(([p]) => String(p).includes("/review"));
    expect(post).toBeUndefined();
  });

  it("shows existing review on reviewed reports (no form)", async () => {
    mockApi();
    renderPage();
    const reviewed = await screen.findByTestId("reviewed-r2");
    expect(reviewed).toHaveTextContent("Great catch.");
    expect(screen.queryByTestId("review-form-r2")).not.toBeInTheDocument();
  });

  it("filters reports by author", async () => {
    mockApi();
    renderPage();
    await screen.findByTestId("report-list");
    fireEvent.change(screen.getByTestId("author-filter"), { target: { value: "emp2" } });
    await waitFor(() => {
      const call = apiMock.mock.calls.find(
        ([p]) => typeof p === "string" && p.includes("authorUid=emp2")
      );
      expect(call).toBeTruthy();
    });
  });
});
